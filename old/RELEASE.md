> [!CAUTION]
> **This release is not supported right now.**
>
> I'm busy rewriting the whole program in a new language. Until the new version is ready:
> - this release gets no further updates;
> - bug reports for this version will not be answered;
> - you can still use it, but at your own risk. Make a backup of your mod first.
>
> The new version will come as a new release on this page. Thanks for sticking around.

**Windows:** `RTW-M2TW-Campaign-Editor.exe` in **Assets** below. **Linux:** `RTW-M2TW-Campaign-Editor-linux.tar.gz` (unpack, then start `RTW-M2TW-Campaign-Editor`). **macOS:** the Windows exe with Wine.

- **Privacy fix.** When you sent a report, the mod's folder name went along as it is, even if it held a word you had put in "Hide also these words". Now such words are cut out of it too, as they already were in the logs and the message.
- Bringing a faction no longer adds the same campaign-map figure twice (the game stopped at the start: "non-unique entry").
- Bringing a building leaves out factions your mod does not have (the game stopped: "Expected faction or culture type").
- Medieval II on Steam in another language: names and texts now go where the game reads them (it could crash on the faction choice screen).
- A new faction can be made from one that plays in no campaign; a click in Units after a failed load gives no error.
- Buildings for many towns: a town gets no second guild building (Medieval II stops on it).
- New regions join the music list of the campaign's own file; Check names factions in the sound files that your mod does not have.
- License: PolyForm Noncommercial 1.0.0 with additional terms (LICENSE.txt in Assets).
