# Add-ons

🇮🇹 [Italiano](it/addons.md)

Add-ons are separate projects that work well with NeXgen and Orca. The engine does not install, start or update them: each one has its own repository and its own instructions.

## Telegram bridge

[orca-telegram-bridge](https://github.com/matteopasseri407/orca-telegram-bridge) lets you talk to a bot of Orca from Telegram: you ask for a read whenever you want, with no open ports, and only one account is admitted.

NeXgen itself does not send or read Telegram messages: that separate project does.

It can read the bot's key by name from NeXgen's secrets deposit, so the key does not have to be pasted into a chat. The details are in its README, section "Using it with NeXgen".

License: see its repository.
