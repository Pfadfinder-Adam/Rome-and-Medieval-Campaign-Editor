# Contributing to RMCE

Every bit of help counts. Thank you for making RMCE (Rome and Medieval Campaign Editor) better.

## Ways to help

- **Report a bug**: press **Report** in the editor (the window *Report a Bug / Suggest*). It sends the logs in one click, and the answer
  comes back in the editor. Please do not open an issue for a bug: the report reaches the author faster.
- **Suggest an idea**: the same window, or the Discord server.
- **Check a translation**: the Russian, Spanish, German and Turkish texts are machine drafts. If you speak one of
  these languages, tell us what reads wrong.
- **Fix or add something in the code**: send a pull request (see below).

## Pull requests

1. Keep one change per pull request, and say in a few words what it does and why.
2. Run the tests before you send it: in the folder `old`, `python -m unittest discover -s tests`.
3. The author reads every pull request. A change that is taken is added to the project by the author and comes out
   with the next update of this repository. The pull request is then closed with a thank-you: this is not a
   rejection.
4. Your nick goes into [CREDITS.md](CREDITS.md). Tell us in the pull request if you want another name, or none.
5. By sending a pull request you confirm that the change is your own work or that you may pass it on, and you agree that
   it is published under the license of RMCE ([LICENSE](LICENSE)). You also allow the author of RMCE to publish it, as
   part of RMCE, under other license terms, now or later. You keep your copyright. Do not send code that is under the
   GPL or another license that does not fit: say where code comes from if it is not yours.

## The old editor in Python (`old/`)

`old/` holds the source of the old editor (0.35.7), written in Python. It is not frozen: you may keep developing it
here. Send your changes as pull requests to this repository, the same way as above.

## Forks

You may change RMCE and share your own version for noncommercial purposes. Its complete source code must be open under
the same license, the `Required Notice:` lines stay, and it says that it is based on RMCE and was changed. Give it a
name of its own. A fix or an idea that helps everyone is welcome back here as a pull request. The author's own releases
are only on this repository's Releases page.
