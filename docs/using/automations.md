---
title: Automations and sequences
description: Give a button several actions, or let DashHub run actions on its own.
order: 40
---

# Automations and sequences

## Give a button several actions

1. In the editor, click the button.
2. Choose the gesture: **Tap**, **Long press** or **Double tap**. Each one has its own list.
3. Click **Add an action** and pick one. Add as many as you want: they run in order. The list can also hold a wait, a repeat or an If with conditions.
4. To change the look of the button when a value changes, click **Add a state**, for example "Muted" with a red color.

**Record what I do** turns your own keys and clicks into actions. F10 stops the recording. Don't type a password while it runs.

## Make an automation

An automation runs actions without a button. This example turns the lights off at 11 PM:

1. Open **Editor → Automations and APIs** and click **New automation**. With no automation yet, go straight to the next step.
2. **What should start it?** Choose **At a set time**, set 23:00, then click **Continue**.
3. **What should it do?** Add the action that turns off your lights, then click **Continue**.
4. **Try it, then turn it on.** Click **Run now** to test it, then **Turn it on**.

**See every setting** shows everything on one page. There, conditions under **Only if** can limit it to some hours, some days or one app.

An automation can also start when a condition is met, when a value changes, on a timer, when a timer ends, when an app comes to the front, when DashHub starts, with a key or a mouse button, or when a part of your screen changes (**Screen reading (Vision)**). The **Templates** tab has ready-made ones.

**Go to page**, **Next page**, **Previous page**, **Switch profile** and **Turn off a profile** have a **Screens** field. Choose one or more screens, or **Every connected screen**. Left empty, they act on the screen you press, or on every connected screen when an automation runs them. A screen that shows its screen saver wakes up to show the change. A page outside the current profile opens with a profile that has it.

A screen set to **Keep this profile** stays on it. The list marks it, and the automation reports it when no screen could switch.

To show a profile while Windows is locked, make one automation that starts when **Locked** is true and runs **Switch profile**, and another that starts when it is false and runs **Turn off a profile**.

Automations work with no screen connected. DashHub keeps reading the values they use, even from online services, until you turn the automation off.

## Keyboard and mouse shortcuts

Choose **A key or a shortcut**, or **A mouse button**. It can be several keys at once, or a key with a mouse button. You can ask for several presses, or for the keys to be held down. The actions run once, or repeat: until you do it again, while you hold it, a number of times, for a while, or until a condition is met.

- The key or the click still reaches the app in front. Pick a shortcut that app doesn't use.
- Modifiers must match exactly. Ctrl + F1 does not run on Ctrl + Shift + F1.
- Holding a key down counts as one press.
- When several shortcuts match, the one with the most keys wins: A + E does not also run the one on E.
- Keys and clicks sent by DashHub itself never start an automation.
- A mouse with more than five buttons on Windows: give the others a key in the mouse's own software. F13 to F24 are free on most keyboards.
- DashHub compares each press with the ones your automations wait for and keeps nothing else.

Linux needs a permission, see [DashHub on Linux](../getting-started/linux.md#optional-keyboard-and-mouse-triggers). macOS needs Accessibility, see [DashHub on macOS](../getting-started/macos.md#permissions).

## Reuse actions: sequences

A sequence is a named list of actions that several buttons and automations can call, so you fix it in one place. Under a list of actions, click **Save as sequence**: it becomes a sequence, and the list now calls it. Elsewhere, add the action **Run a sequence**. The **Sequences** tab lists them all, with how many places call each one.

The exact rules and the JSON are in [Automations](../reference/automations.md) and [The format of deck.json](../reference/deck-format.md).
