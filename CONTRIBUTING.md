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
2. Run the tests before you send it: `cd rust` and `cargo test --workspace`.
3. The author reads every pull request. A change that is taken is added to the project by the author and comes out
   with the next update of this repository. The pull request is then closed with a thank-you: this is not a
   rejection.
4. Your nick goes into [CREDITS.md](CREDITS.md). Tell us in the pull request if you want another name, or none.
5. By sending a pull request you allow the author of RMCE to use, change and publish your change under the license
   of RMCE (LICENSE: PolyForm Perimeter, and the GPL from a release's start date), now and later.

## The old editor in Python (`old/`)

`old/` holds the source of the old editor (0.35.7), written in Python. It is not frozen: you may keep developing it
here. Send your changes as pull requests to this repository, the same way as above.

## Forks

A fork is your own sandbox: try things there, then send what you found back here as a pull request. The license does
not allow releasing a fork as an editor of its own (it would compete with RMCE), until the release it is made from
has reached its start date (LICENSE).
If you want a version of your own (for example the Python editor with your changes), send it as a pull request: it
comes out as a signed release on this repository's Releases page. Download RMCE only from that page, never from other
places.
