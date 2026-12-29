---
title: Proxmox VE
description: List, start and stop the virtual machines and containers of a Proxmox VE server.
order: 580
---

# Proxmox VE

Lists the virtual machines and containers of a Proxmox VE server or cluster, with their state, CPU and memory, and starts, shuts down or reboots them.

1. In Proxmox, open **Datacenter → Permissions → API Tokens** and add a token for your user, named `dashhub`. Copy the secret: Proxmox shows it only once.
2. A token with **Privilege Separation** ticked (the default) can do nothing until you give it a role. Under **Datacenter → Permissions**, add an **API Token Permission**: the `PVEAuditor` role on `/` to see your guests. For the buttons, also add `PVEVMUser` on `/vms`, which allows starting and stopping them.
3. In **Editor → Extensions → Proxmox VE**, turn it on and enter the address (like `https://192.168.1.20:8006`), the **Token ID** (like `root@pam!dashhub`) and the secret.
4. Proxmox comes with a certificate that only it vouches for. If the address is your own server on your home network, tick **Accept a self-signed certificate**. Leave it off for a server outside your home, or give Proxmox a real certificate.
5. Add the **Proxmox guests** widget. Tap it to see every guest with **Start**, or **Reboot** and **Shut down**, which ask for a second tap. **Start or stop a Proxmox guest** is also an action for buttons, with **Stop now** for a guest that won't shut down.

The token stays on this PC and only goes to your server. Starting and stopping are marked as sensitive: on a page you import, these buttons stay off until you approve them. Templates are left out.
