<div align="center">

<h1><img alt="text-to-collage: turn a piece of writing into an abstract collage cover" src="docs/gallery/hero.jpg" width="830"></h1>

**text-to-collage is an agent skill that turns a piece of writing into an abstract collage cover.**

It works from originals in museum and open image collections, has 13 compositions, and needs no image model or API key.

English · [中文](README.zh.md)

[What it makes](#what-it-makes) · [Sample output](https://chefzihengchen.github.io/text-to-collage/) · [Install](#install) · [How it compares](#how-it-compares) · [Why I built it](#why-i-built-it) · [When not to use it](#when-not-to-use-it)

</div>

<br>

Once it's installed, ask your agent in plain words:

- *"Make a header image for this blog post."*
- *"Make an image for this LinkedIn post, 1.91:1."*
- *"Here's the intro to this week's newsletter. Make a cover."*
- *"Make a 16:9 image for this thread."*
- *"Same text, make another one."*

The agent reads the text, chooses a composition, and looks for material in open collections. It makes one picture, checks it, and fixes what is wrong. Within 8 minutes you get a 2400×2400 master, five platform sizes, and a list of sources.

<img src="docs/gallery/demo.gif" alt="One real run: the text, the relation the agent read and the compositions it listed, the material it found, the first picture and the fix, the master and its sizes" width="830">

This is one real run, on the "Why I built it" section of this README. It took 3.4 minutes. [Open the full report page](https://chefzihengchen.github.io/text-to-collage/) (with the 2400×2400 master, five platform sizes, source credits, and three more sample runs).

## What it makes

The nine pictures below were all made with it.

<table>
<tr>
  <td width="33%"><img src="docs/gallery/wall-01.jpg"></td>
  <td width="33%"><img src="docs/gallery/wall-02.jpg"></td>
  <td width="33%"><img src="docs/gallery/wall-03.jpg"></td>
</tr>
<tr>
  <td><img src="docs/gallery/wall-04.jpg"></td>
  <td><img src="docs/gallery/wall-05.jpg"></td>
  <td><img src="docs/gallery/wall-06.jpg"></td>
</tr>
<tr>
  <td><img src="docs/gallery/wall-07.jpg"></td>
  <td><img src="docs/gallery/wall-08.jpg"></td>
  <td><img src="docs/gallery/wall-09.jpg"></td>
</tr>
</table>

## Install

You need Python 3.10 or later and a coding agent. I built it in Claude Code and tested it in Claude Code, Codex and Antigravity.

It is a standard Agent Skill, so it installs into any agent that reads them, including Claude Code, Codex and Cursor. Run this in your project folder (the command needs Node.js 22.20 or later; without it, use the clone below):

```bash
npx skills add ChefZihengChen/text-to-collage
```

In Claude Code you can also install it as a plugin. Type this in a session:

```
/plugin install text-to-collage --marketplace ChefZihengChen/text-to-collage
```

Then ask your agent:

> Make a cover for this text: (paste your text)

The first time, the skill checks for three Python libraries (Pillow, numpy and certifi). If one is missing, the agent asks before installing it. The finished pictures land in `text-to-collage/<name>/out/` inside your project.

The skill goes online to find materials in open museum collections. Some agents keep commands offline by default, and Codex is one of them. In Codex, add these two lines to `~/.codex/config.toml`, then set the permission mode below the message box to Custom (config.toml):

```toml
[sandbox_workspace_write]
network_access = true
```

The skill tests the connection in its first second and tells you straight away if it is offline. Once it can get online, carry on from where it stopped.

The instructions the program hands to the agent, and the reference docs, are written in Chinese. Agents read them and reply in your language.

### From a clone

```bash
git clone https://github.com/ChefZihengChen/text-to-collage.git
```

```bash
cd text-to-collage
```

```bash
python3 -m pip install -r requirements.txt
```

Run the demo to confirm the setup works. It needs no agent, takes about 20 seconds, and draws 4 sample pictures.

```bash
python3 skills/text-to-collage/scripts/run.py demo
```

Then open your agent in this folder and ask for a cover. `AGENTS.md` points it to the skill.

You can also skip the agent and write a design by hand. Follow [`ABSTRACT.md`](skills/text-to-collage/references/ABSTRACT.md) or edit one of the examples in `skills/text-to-collage/examples/abstract/`, then run:

```bash
python3 skills/text-to-collage/scripts/run.py render skills/text-to-collage/examples/abstract/signal.json --out my-cover
```

## How it compares

You hand over a piece of writing and get back a cover you can post. It comes in five platform sizes, with the source and license of every material listed. You write no prompt, hunt for no images, and pay for no image model.

| | text-to-collage | Image model | Collage by hand in a design tool |
|---|---|---|---|
| What you do | **Paste your text and get a picture within 8 minutes** | Write a prompt, then rewrite it until the result fits | Find images, cut them out, arrange them |
| The picture | **Originals from museums and open collections: paintings, prints, old photographs and objects, with their age and handwork showing** | Generated by the model | Whatever you manage to find |
| How it follows the text | **Reads the relation the text is about, then chooses a composition for that relation** | Depends on the prompt | Up to you |
| What you get | **A 2400×2400 master and five platform sizes, each laid out separately** | One picture at the ratio you ask for | You redo the layout for each size |
| Sources and licenses | **A list with every picture. Only public domain, CC0 and CC BY material, with required credits spelled out** | The picture is generated, so there are no originals | You look them up and keep track |
| Cost | **The agent you already use, with no image model key or subscription** | An API key or a subscription | Your time |

It makes abstract pictures only. There are no words in the picture, and no specific person, product or logo.

## Why I built it

While I was building a company website, I looked at a lot of web pages, visual styles and image tools. Most of what I found came out one of three ways. Some gave me small, simple assets that could not carry a picture alone. Some drowned me in effects as soon as the page opened. The rest translated the words literally, with a light bulb for an idea and a handshake for a partnership, pictures everyone has seen. I wanted a fourth kind, one that stays quiet and still makes people stop and look.

Taste is hard to define. A style can be broken into symbols and proportions and copied. Taste is closer to instinct, something the person making the picture knows with their eyes and hands. I wanted to find out whether that knowledge could be written down so an agent could follow it every time.

What I could write down is how a collage maker works. Find the relation the text is about, then choose a composition. Look at the material before deciding what to use. Put the accent color in one place, where the story turns. Leave out the literal stock images.

Engineering taste sometimes means going against the obvious and giving the less likely choice more weight. A language model computes what is most likely to come next. An artist does not choose that way, and sometimes picks the least likely option there is. So when it is time to choose a composition, the agent lists a few that fit the text and the program draws one of them, with better odds for the compositions that rarely come to mind.

A few of the rules came from getting it wrong first. For a while most of the pictures were one photograph with a dot and a line, which is hardly a collage. That led to the composition library, which now has 13 layouts. Colors picked by an algorithm looked worse than colors picked by hand, so there is no default palette, and the agent chooses colors from the text and the material it found. I also had a second agent pick the best picture by my criteria, and it picked the one I liked least. Since then the program checks only what can be measured: source resolution, sharpness, cropping and license.

Today the method and the checks reproduce reliably, and most of the pictures it makes match my taste.

The look is inspired by Anthropic's visual style, with its cut-paper shapes, visible handwork and sparing use of color. This project is not affiliated with Anthropic and uses none of its assets.

## 13 compositions

A composition fixes the layout only: how many layers there are, which regions sit on each layer, and which region overlaps which. Material and color are decided separately for each picture, from the text and from what the agent found.

<img src="skills/text-to-collage/references/compositions.jpg" alt="Layout overview of the 13 compositions">

Run the same text twice and you get two different pictures, like the pair below. Each time, the agent lists a few compositions that fit and the program draws one, with better odds for those that are chosen less often.

<table>
<tr>
  <td width="50%"><img src="docs/gallery/same-text-a.jpg"></td>
  <td width="50%"><img src="docs/gallery/same-text-b.jpg"></td>
</tr>
</table>

## When it's working, you'll see

- Before it makes anything, the agent says what relation it read in the text and lists 2 to 4 compositions that can show it.
- The program draws one. The agent then looks for material, goes through everything it found, and decides what this picture will use.
- After the first picture, the agent checks its own work and revises it at most twice.
- `text-to-collage/<name>/out/` holds `master.png` (2400×2400), five platform sizes (1.91:1, 16:9, 4:5, 3:4, 2.35:1), `CREDITS.md` and `report.html`. Each size is laid out separately, so nothing is cropped from the master.
- The whole run takes no more than 8 minutes.

If any of these doesn't match what you see, please open an issue.

The program checks four things by measurement.

| Check | Standard |
|---|---|
| Real material | The source is at least 2000 px on its long edge and is enlarged no more than 1.3× |
| Sharpness | The picture fails if blurred areas (shape without detail) cover more than 6% of it |
| Sizes | Nothing is cut off in any platform size |
| License | Only public domain, CC0 and CC BY material, with sources written to `CREDITS.md` |

## The rules of the pictures

Each picture shows one relation from the text. It is put together from two kinds of things: real material (paintings, prints, old photographs, objects) and print surfaces drawn by the program (paper, grid paper, contour lines, solid card), with flat geometric shapes laid on top. When the text carries strong feeling or a strong opinion, light and motion effects are added. The accent color appears once. The other colors are chosen from what the text is about, and there is no default palette. No words appear in the picture. The full rules are in [`ABSTRACT.md`](skills/text-to-collage/references/ABSTRACT.md), and [`docs/FOLDERS.md`](docs/FOLDERS.md) says what each folder holds (both in Chinese).

## When not to use it

| You need | Better choice |
|---|---|
| A title or body text in the picture | A layout tool. Its pictures contain no words. |
| A specific person, product or screen | A photograph or a screenshot |
| A series of covers that all look alike | A template. Every picture it makes is different. |
| A picture in a few seconds | An image model |
| A layered source file you can edit | A design tool. It delivers image files. |

## License

The code is under the MIT license; see [`LICENSE`](LICENSE). The real material the tool finds keeps its own license, and each picture's sources are listed in its `CREDITS.md`. Sources for the pictures on this page are in [`docs/gallery/CREDITS.md`](docs/gallery/CREDITS.md).

## About

Made by **Ziheng Chen**. You can find me on [GitHub](https://github.com/ChefZihengChen) and [LinkedIn](https://www.linkedin.com/in/zane-chen-374b8b2ab/).

If you find it useful, star the repo.
