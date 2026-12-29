---
title: Rights between the server and each PC
description: What the server lets each PC do, and what each PC lets the server do.
order: 90
---

# Rights between the server and each PC

## What the server lets each PC do

The server decides what each linked PC may do with it. These rights are chosen in "Link a PC" and stay editable with the "Rights" button of each PC in Settings, Server. Each PC's row shows both directions: "Office PC allows: Recommended (50 actions)" and "Role of Office PC here: Editor".

The "Rights" button offers three roles. Each one is only a set of the rights below:

| Role | Rights it turns on |
| --- | --- |
| Screens only | Show the server's pages, Control from its screens |
| Editor | Same, plus Edit the server's pages and See every device |
| Admin | Every right |

"Details" under the roles shows each right as a switch. A mix that matches no role shows as "Custom". "Link a PC" offers the same roles. It starts on "Editor" for the first PC, which sends its pages to the server, and on "Screens only" for the next ones. The Default column below is the Editor role.

Automations run with no screen, so no device rule stops them. A PC that may edit the server's pages but not control the PCs cannot add or change an automation or a sequence that starts a PC's action.

A PC that may not edit the server's pages gets them without the URL, headers and body of their API requests, as a screen does.

| Right | Default | What it does |
| --- | --- | --- |
| Show the server's pages | on | The screens paired to this PC can show the server's pages. |
| Edit the server's pages | on | The editor on this PC can change the server's pages, as the server's own editor would. |
| Control from its screens | on | A press on a screen of this PC can run the server's actions and those of the other PCs. |
| See every device | on | The PC lists the devices of the server and of the other PCs. |
| Manage the devices | off | The PC can change what the server's own screens may do and which PCs each of them may control. |
| Manage the linked PCs | off | With "Edit the server's pages", the PC can also change the server's extensions. The right covers renaming and removing the other PCs and changing their rights, never its own, but the editor on a PC has no button for that: use the server's editor. |

### Link a PC again

A reinstalled PC, or one whose certificate changed, keeps its place with "Link again" on its row in Settings, Server. On the PC, unlink it if it is still linked, choose "DashHub server" and paste the new link. It comes back under the same id, so the pages aimed at it keep working, and it keeps the rights the server gave it, its rules and the screens paired with it. What the server may do on the PC is chosen again when you paste the link. Each row also shows the PC's DashHub version and flags a PC older than the server.

A PC always decides which PCs its own screens may control. The server's editor shows those rules read-only ("Set by Office PC" in the "PCs it can control" column), and neither the server nor another PC can change them.

## Rights on each PC

In DashHub on the PC, Settings, Linked server shows three presets with a summary of what they allow:

| Right | Recommended | Refuse everything | Allow everything |
| --- | --- | --- | --- |
| Everyday actions (media, volume, apps, links) | on | off | on |
| Share the status (CPU, memory, volume, song) | on | off | on |
| Share this PC's extensions (their widgets show on the server's pages, their settings stay on the PC) | on | off | on |
| Share this PC's pages (the server's screens can show them while the PC is on, and their buttons also need Everyday actions) | off | off | on |
| Sleep | on | off | on |
| Keyboard, mouse and clipboard | off | off | on |
| Shut down | off | off | on |
| Restart | off | off | on |
| Approved commands | off | off | on |

Each right can also be changed on its own, under "Set each right". "Allow everything" asks for confirmation and lists what it allows.

Shutdown and restart are never forced. The PC waits for the delay set on it (60 seconds by default, up to 10 minutes), shows a notification, and can cancel from Settings, Linked server. With no delay, there is no notification and nothing to cancel. An automation can also cancel with "Cancel shutdown".
