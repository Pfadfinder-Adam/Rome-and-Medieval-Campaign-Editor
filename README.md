> [!CAUTION]
> **Version 0.35.7 is not supported right now.**
>
> The whole program is being rewritten. Until the new version is out, 0.35.7 gets no further fixes and its bug reports are
> not answered. You can still use it at your own risk: make a backup of your mod first.

# <img src="assets/icon_256.png" width="64" alt="" align="top"> RMCE™ (Rome and Medieval Campaign Editor)

**A campaign editor and mod tool for Rome: Total War (RTW, with REX) and Medieval II: Total War (M2TW, Medieval 2,
with M2EX).** Factions, the map, towns, armies, characters, units, buildings, diplomacy, texts and pictures - all in one
window, no digging through files. Every change is shown before it is written, and a backup lets you go back. Free.

It edits the files modders know - `descr_strat.txt`, `descr_sm_factions.txt`, `export_descr_unit.txt` (EDU),
`export_descr_buildings.txt` (EDB), `descr_regions.txt`, `map_regions.tga`, `campaign_script.txt` - and keeps them tied
together.

[![Guide](https://img.shields.io/badge/Guide-Wiki-2b6cb0?style=for-the-badge)](https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor/wiki)
[![Open reports](https://rtw-m2tw-campaign-editor-reports.rmce.workers.dev/badge?kind=open)](https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor/wiki/Reporting-a-bug)
[![Reports fixed](https://rtw-m2tw-campaign-editor-reports.rmce.workers.dev/badge?kind=fixed)](https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor/wiki/Reporting-a-bug)
[![Discord](https://img.shields.io/badge/Discord-join%20us-5865F2?style=for-the-badge&logo=discord&logoColor=white)](https://discord.gg/uqA9MEn4Z)
[![Support me on Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/pfadfinder)

[![RMCE - video overview](https://img.youtube.com/vi/m1sCPg-Lzsw/hqdefault.jpg)](https://www.youtube.com/watch?v=m1sCPg-Lzsw)

## 🚀 Get started

1. **Get** the editor from this repository's **Releases** (on the right of this page) - only from there, never a copy
   from another site or a chat. By downloading or using the editor you agree to its [license](LICENSE).
2. **Start it** and pick the game or the mod you build on.
3. **Change something**, press **Preview**, then **Apply**. Didn't like it? **Undo** or **Restore**.

Windows may warn about the exe because it is not signed yet: *More info > Run anyway*.

## 🧩 Works with

| Game | Original exe | With the engine |
|---|---|---|
| **Rome: Total War** (Gold / Steam), **Barbarian Invasion**, **Alexander** | works, the game's own limits apply | **REX** |
| **Medieval II: Total War** and Kingdoms | works, the game's own limits apply | **M2EX** |

Any mod of these games loads - a big one like HLR or a small one that only changes a few files.

## 🧰 What you can do

| Area | What you do there |
|---|---|
| **Factions** | make a new one or duplicate one; names, colours, money, towns, leader and heir, garrisons, diplomacy, victory |
| **Campaign map** | move towns, armies and fleets; paint regions, terrain, climates, rivers and heights; make the map 3 x bigger; see it in 3D |
| **Units and buildings** | every line as a field; models in 3D; bring them from another mod |
| **Characters** | traits, retinue, ages, names, the family tree, portraits |
| **Pictures** | every picture of a faction replaced or recoloured, emblem and banners made |
| **Rules and scripts** | every campaign setting with its meaning; ready Plugins; your own scripts made of blocks |
| **Safety** | your own mod folder, preview, backups with Restore, Undo / Redo, Check mod files |

## 🛠 Source code

This repository holds the editor's full source code.

| Folder | What is in it |
|---|---|
| `rust/` | the editor's core: reading, checking and writing the games' files |
| `window/` | the editor's window |
| `assets/` | icons, sounds, themes, UI languages, built-in Plugins |
| `tests/` | test data and expected results |
| `docs/` | the guide (wiki) and pictures |
| `old/` | the old editor in Python (0.35.7): you may keep developing it here |

Every bit of help counts: a bug report, an idea, a translation check, a fix. Don't be shy - let's make RMCE better
together. Want to help with a fix or a feature? Read [CONTRIBUTING.md](CONTRIBUTING.md) first.
Using RMCE's code or its way of working in your own project? Read [AGENTS.md](AGENTS.md): it says which lines to keep.

## ⚠️ Something went wrong?

Press **Report** in the editor (the window *Report a Bug / Suggest*). It sends the logs in one click - no account, your names cut out
first - and the answer comes back right in the editor. Please add a screenshot or a short video.

## 🔗 Links

| | |
|---|---|
| 📖 [Guide](https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor/wiki) | installing, first steps, FAQ, reporting a bug |
| 📝 [Changelog](CHANGELOG.md) | what changed in each version |
| 🙏 [Credits](CREDITS.md) | the testers and everyone who helped |
| 💬 [Discord](https://discord.gg/uqA9MEn4Z) | questions, ideas, news |
| ▶ [YouTube](https://www.youtube.com/channel/UC8j5rv6mTmtvRR8u7NmaCvQ) | videos, each checked in the game |
| 🔒 [Security](SECURITY.md) | report a security problem privately |
| ☕ [Ko-fi](https://ko-fi.com/pfadfinder) · [GitHub Sponsors](https://github.com/sponsors/Pfadfinder-Adam) | support the work |

## ☕ Why support it

I'm building a tool that finally lets us improve the games of our childhood ourselves - without digging through files
every time, without the fear of breaking something, and without everything falling apart because we forgot one step.
The editor is free and stays free. It is built with the help of AI, which costs money every month; if the tool saves
you time, a coffee on [Ko-fi](https://ko-fi.com/pfadfinder) or [GitHub Sponsors](https://github.com/sponsors/Pfadfinder-Adam)
keeps new features coming. Thank you!

## 🤝 Made a mod with it?

Please mention the editor in your mod's description and add a link to this page, so other modders can find it too:

```
Made with RMCE (Rome and Medieval Campaign Editor): https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor
```

## Privacy

The editor sends nothing over the network unless you press **Send** in *Report a Bug / Suggest* (then only what that
window shows). It asks for the author's answers to your reports (by report number only) and asks GitHub for the
number of the newest release; both can be turned off in Settings. Details: [PRIVACY](PRIVACY), [SECURITY.md](SECURITY.md).

## License

Copyright (C) 2026 Pfadfinder (Adam) - [Pfadfinder-Adam](https://github.com/Pfadfinder-Adam), the author of
RMCE (Rome and Medieval Campaign Editor).

All code in this repository, `old/` included, is licensed under the
[PolyForm Perimeter License 1.0.1](https://polyformproject.org/licenses/perimeter/1.0.1). You may read, build, change
and use it; you may not use it to make a competing product. Keep the Required Notice lines of [LICENSE](LICENSE) in
every copy: credit to the author is required. A project built on RMCE's code or modelled on its behaviour credits it
with this line:

```
Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
```

Each release from 0.35.7 on is also licensed under the [GNU GPL, version 3](https://www.gnu.org/licenses/gpl-3.0.html)
6 months after it is built ([PolyForm Countdown 1.0.0](https://polyformproject.org/licenses/countdown/1.0.0)). From
that date you may also share and sell your own version of that release, if you give its source code under the same
GPL. The exact date is in that release's LICENSE.txt (in Assets); newer releases keep their own date. Releases 0.35.5
and 0.35.6 keep what they came with: [MIT](https://opensource.org/license/mit) after their date.

An unofficial fan tool, not made, approved or supported by SEGA or Creative Assembly. Total War, Rome: Total War and
Medieval II: Total War are trademarks of their owners; REX and M2EX belong to their authors.
