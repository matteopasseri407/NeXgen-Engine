"""One gated model and the watcher of its clock and of the games.

One job: decide when a model behind the gate is up. A request starts it (`GateModel.ensure_up`), the
watcher stops it after `idle_minutes` without one, and a program of `game_processes` takes the card
back at once, from a model the gate started or is starting. A model somebody started by hand is never
stopped. `gate` owns the HTTP side and imports these names.

Nobody waits on anybody across threads: the watcher never takes the lock of a start. It counts the
game on the model (`games_seen`); the start reads that count while it waits and undoes what it
launched, and a request being answered reads it to end with the busy-card sentence.
Around an idle stop and a start, `gate_resume` keeps the conversation when the declaration asks.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

from nexgen_core.i18n import t

from . import gate_resume, model_slot, slot_state, video_memory
from .gate_mcp import McpTools
from .models_config import DEFAULT_IDLE_MINUTES, ModelSpec

#: How often the watcher looks at the idle clocks.
IDLE_CHECK_SECONDS = 30
#: How often it looks for a game, only while a model the gate started (or is starting) holds the card.
GAME_CHECK_SECONDS = 10
#: What the gate started, under the lane's state folder.
STATE_NAME = "gate.json"


class GateError(Exception):
    """The gate cannot do what was asked; the message is what a person reads."""


class CardBusy(GateError):
    """The card is busy with a game or another program: refuse now, never start a model behind it."""


def card_busy_message() -> str:
    return t("The video card is busy: try again later")


def started_by_gate() -> dict[str, str]:
    """Model -> when the gate started it; only these are ever stopped by the gate on its own."""
    row = slot_state.read(STATE_NAME).get("started")
    return dict(row) if isinstance(row, dict) else {}


def mark_started(name: str) -> None:
    row = started_by_gate()
    row[name] = slot_state.now().isoformat(timespec="seconds")
    slot_state.write(STATE_NAME, {"started": row})


def mark_stopped(name: str) -> None:
    row = started_by_gate()
    if row.pop(name, None) is not None:
        slot_state.write(STATE_NAME, {"started": row})


@dataclass
class GateModel:
    """One model behind the gate: its declaration, its clock and the lock a start takes."""

    spec: ModelSpec
    specs: list[ModelSpec]
    siblings: list[ModelSpec]
    tools: McpTools | None = None
    last_seen: float = field(default_factory=time.monotonic)
    lock: threading.Lock = field(default_factory=threading.Lock)
    #: Requests being served right now: a model in the middle of one is never idle.
    in_flight: int = 0
    serving: threading.Lock = field(default_factory=threading.Lock)
    #: True while a start is under way: the watcher leaves the stop to that start.
    starting: bool = False
    #: Times a game took the card from this model; a change tells a start or an answer to give up.
    games_seen: int = 0
    #: The idle clock at the last save of the conversation: a stop that failed does not write it again.
    saved_seen: float = -1.0

    @property
    def idle_minutes(self) -> int:
        return self.spec.gate.idle_minutes if self.spec.gate else DEFAULT_IDLE_MINUTES

    @property
    def runs_tools(self) -> bool:
        return bool(self.spec.gate and self.spec.gate.tools)

    def touch(self) -> None:
        """A request arrived: the idle clock starts again."""
        self.last_seen = time.monotonic()

    def begin(self) -> None:
        """A request starts: the idle clock restarts, and the watcher must not stop the model under it.

        A turn can run for minutes (a long generation, a slow tool server), and the watcher
        woke every half minute: with the clock reset only on arrival, it stopped a model that
        was answering, and the rest of that turn failed against a closed port.
        """
        with self.serving:
            self.in_flight += 1
        self.touch()

    def end(self) -> None:
        """A request ends, answered or not: from now on the idle clock runs again."""
        with self.serving:
            self.in_flight = max(0, self.in_flight - 1)
        self.touch()

    def serving_request(self) -> bool:
        with self.serving:
            return self.in_flight > 0

    def ensure_up(self) -> None:
        """Start this model if it is down, after stopping the other gated one; raise `GateError` if it cannot.

        With a game open the request is refused even when the model the gate started is still up."""
        with self.lock:
            seen = self.games_seen
            up = model_slot.probe(self.spec)
            if up and self.spec.name not in started_by_gate():
                return  # started by hand: the gate only passes requests on
            game = video_memory.game_running(self.spec.game_processes)
            if game:
                print(t("{name}: refused, a game holds the video card ({game})", name=self.spec.name, game=game), flush=True)
                raise CardBusy(card_busy_message())
            if up:
                return
            self.starting = True
            try:
                self._start(seen)
            finally:
                self.starting = False

    def _start(self, seen: int) -> None:
        for other in self.siblings:
            if model_slot.probe(other):
                model_slot.stop_named(self.specs, other.name)
                mark_stopped(other.name)
        # The sibling just stopped takes a moment to give its video memory back.
        reason = video_memory.wait_for_memory(self.spec.vram_gb or video_memory.DEFAULT_NEED_GB)
        if reason:
            print(f"{self.spec.name}: not started, the video card is busy ({reason})", flush=True)
            raise CardBusy(card_busy_message())
        outcome = model_slot.use(
            self.specs, self.spec.name, self.idle_minutes, force=True,
            abort=lambda: card_busy_message() if self.games_seen != seen else None)
        up = bool(outcome.payload.get("ok"))
        if up:
            mark_started(self.spec.name)
            if video_memory.game_running(self.spec.game_processes):  # the load ended between two looks
                self.games_seen += 1
        if up and self.games_seen == seen:
            gate_resume.restore(self.spec, abandon=lambda: self.games_seen != seen)
        if self.games_seen != seen:  # the game came during the start: nothing of it stays loaded
            if up:
                self._stop()
            raise CardBusy(card_busy_message())
        if not up:
            raise GateError(str(outcome.payload.get("message") or t("{name} could not be started", name=self.spec.name)))
        self.touch()

    def _stop(self) -> bool:
        outcome = model_slot.stop_named(self.specs, self.spec.name)
        if not outcome.payload.get("ok"):
            return False
        mark_stopped(self.spec.name)
        return True

    def _game_open(self) -> bool:
        return bool(video_memory.game_running(self.spec.game_processes))

    def holds_card(self) -> bool:
        """Whether a game would have to take the card from this model, known without asking the system."""
        return bool(self.spec.game_processes) and (self.starting or self.spec.name in started_by_gate())

    def give_up_card(self, game: str) -> None:
        """A game is running: tell whoever starts or answers, then stop the model, answer or no answer."""
        self.games_seen += 1
        print(t("{name}: the video card goes to the game ({game})", name=self.spec.name, game=game), flush=True)
        if not self.starting:
            self._stop()  # another command holding the machine lock makes the next pass try again

    def stop_if_idle(self) -> bool:
        """Stop the model when the gate started it and nothing asked for it in time; True when it stopped."""
        if self.spec.name not in started_by_gate():
            return False
        if self.serving_request() or time.monotonic() - self.last_seen < self.idle_minutes * 60:
            return False
        if not self.lock.acquire(blocking=False):  # a request is at work: the watcher does not wait for it
            return False
        try:
            if self.serving_request() or time.monotonic() - self.last_seen < self.idle_minutes * 60:
                return False
            if self.saved_seen != self.last_seen:
                self.saved_seen = self.last_seen
                gate_resume.save(self.spec, abandon=self._game_open)
                if self.serving_request():  # a request came during the save: the model stays up, the chat in it
                    gate_resume.discard(self.spec.name)
                    return False
            return self._stop()
        finally:
            self.lock.release()

    def close(self) -> None:
        if self.tools is not None:
            self.tools.close()


def check_games(models: list[GateModel]) -> None:
    """One look at the running programs, and only when a model of the gate holds the card."""
    holding = [model for model in models if model.holds_card()]
    if not holding:
        return
    game = video_memory.game_running(holding[0].spec.game_processes)
    if game:
        for model in holding:
            model.give_up_card(game)


def watch(models: list[GateModel], stop_event: threading.Event | None) -> None:
    """The watcher: games every `GAME_CHECK_SECONDS`, idle clocks every `IDLE_CHECK_SECONDS`."""
    event = stop_event or threading.Event()
    specs = [model.spec for model in models]
    idle_due = time.monotonic() + IDLE_CHECK_SECONDS
    while not event.wait(min(GAME_CHECK_SECONDS, IDLE_CHECK_SECONDS)):
        try:
            check_games(models)
        except Exception as exc:  # nexgen: allow reason="a watcher pass that fails is written to the log and retried on the next one"
            print(t("game check failed: {error}", error=exc), flush=True)
        if time.monotonic() < idle_due:
            continue
        idle_due = time.monotonic() + IDLE_CHECK_SECONDS
        try:
            gate_resume.sweep(specs)
        except OSError as exc:  # nexgen: allow reason="a watcher pass that fails is written to the log and retried on the next one"
            print(t("cleanup of the saved conversation failed: {error}", error=exc), flush=True)
        for model in models:
            try:
                model.stop_if_idle()
            except Exception as exc:  # nexgen: allow reason="a watcher pass that fails is written to the log and retried on the next one"
                print(t("idle check of {name} failed: {error}", name=model.spec.name, error=exc), flush=True)
