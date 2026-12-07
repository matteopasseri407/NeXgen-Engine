# The browser

🇮🇹 [Italiano](it/browser.md)

The assistant works in your own Chrome, in front of you. It does not start a browser of its own and it opens no debug
door. The browser server is Playwright's, in extension mode, and the Playwright Extension is the only way in.

## Once per computer

1. Install "Playwright Extension" from the Chrome Web Store, in the Chrome profile you use.
2. Ask the assistant to open a page. Chrome must already be running. A page asks you to approve the connection and to
   choose what it may use: one tab group, or some tabs. Choose nothing and it gets a new blank tab.
3. Optional: open the extension, "Manage clients", copy the token and save it as `PLAYWRIGHT_MCP_EXTENSION_TOKEN` in
   your secrets. With it you stop approving every time. The token belongs to one browser profile.

On a computer with a screen, `nexgen doctor` reminds you of this until the token is set.

## What it can and cannot do

- It reaches only the tabs it owns: the ones you chose, the ones it opened and the ones you drag into its group.
  Several assistants can be connected at once, each with its own tabs.
- It can read browser-wide data such as cookies. It cannot change browser-wide state: adding or clearing cookies and
  granting permissions are refused.
- A web page cannot register tools for the assistant.

## If you used the old way

The old way started a separate Chrome with a debug port and a profile of its own. It is gone, with its launcher and its
scheduled task. The next `nexgen sync` removes the launcher and the task by itself. The old profile folder stays on
disk: delete it if you want the space back. Log in again in your own Chrome if the sessions were only in that profile.

## A server with no screen

The extension needs a Chrome window, so there is nothing to attach to. Leave the browser module off
(`nexgen modules set browser absent`), or use Playwright's isolated browser, which has no extension and no access to
your accounts. Use it only for read-only, anonymous work.
