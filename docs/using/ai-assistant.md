---
title: The AI assistant
description: Ask the AI of the editor to build or change your pages, choose the model, and control what it does.
order: 60
---

# The AI assistant

The **AI** button, at the bottom right of the editor, opens a conversation about the page you are on. Ask it to redo the page, to build one from your Home Assistant devices, or to make a profile, an automation or a sequence. It reads the real names from your PC first, then changes the deck in front of you. One **Undo** takes back everything it did for a message.

It builds pages that follow what you do: stacks that show your call, then your music, then the clock, widgets that only appear when they are useful, keys that say their state, tiles that change color when something needs you. It takes ideas from the ready-made pages of the catalog, and follows the style of your theme, by its name and its colors, unless you ask for another.

Ask it for a custom widget and it writes a Custom HTML one: "a candle that burns down with my timer", "a retro radio for my music". A few words are enough, because it picks the idea, the style and the details itself, and takes its colors from your theme. Name a style if you want one, such as pixel art, a poster or brushed metal. To change it afterward, select the widget and say what to change. The widget reaches no website until you allow it.

Choose the AI in **Settings → AI assistant**: your ChatGPT subscription, OpenAI, OpenRouter, Ollama, LM Studio, or any address that speaks the OpenAI format. Pick a model that can call tools, or it can only talk.

Choose the model and its effort under the message box, or in the settings. DashHub picks none for you: big models and a high effort answer better, but use up a plan or credit faster. Leave the effort on automatic to use the model's own.

With **Manual**, each change comes as a card that shows the result: the page drawn small, a custom widget already running, or what starts an automation and what it does, step by step. For a page, it lists what each key does, what is in the stacks and when each part shows. You accept or refuse. **Allow everything** lets it work without asking, actions and extensions included. Switch between the two under the message box or in the settings.

With a ChatGPT subscription, the panel shows how much of your 5-hour and weekly limits is used. The ChatGPT sign-in doesn't give these numbers, so they come from the Codex app on this PC when it uses the same account.

The **i** button at the top of the panel shows what the conversation has used so far: the tokens read, the ones that came from the cache, and the ones written. To use fewer, DashHub sends the open page instead of the whole deck, and only what was said in your earlier messages, without the lookups the AI made for them. Start a new conversation when you move on to something else.

The microphone writes what you say. The first time, DashHub asks before it downloads a dictation model. It suggests TinyASR by Telegram, about 35 MB, in the language of DashHub. TinyASR understands one language at a time: if you speak another one, pick it in the settings. Nemotron 3.5 (about 500 MB) recognizes the language by itself. The settings also let you remove the model or install it again.

What is sent, and to whom, is in [Privacy](privacy.md#what-leaves-your-pc). To use an AI app outside DashHub instead, turn on the MCP extension.
