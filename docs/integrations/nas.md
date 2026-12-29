---
title: NAS
description: Follow a Synology, TrueNAS or Unraid NAS, and restart or shut down some of them.
order: 590
---

# NAS

Shows up to four NAS: free space, state of each volume, temperature and health of each disk, processor, memory, network speed and alerts. It can also restart or shut down a Synology or a TrueNAS.

First prepare an account or a key on the NAS, made only for DashHub:

- **Synology (DSM 7).** In DSM, open **Control Panel → User & Group → Create** and make an account named `dashhub` with a long password. Put it in the **administrators** group, because DSM shows its disks to nobody else. On the next pages, choose **No access** for every shared folder and **Deny** for every application. DashHub can't type a 2-step code, so leave 2-step sign-in off for this account. If DSM asks every administrator for one, take this account out of that rule under **Control Panel → Security → Account**.
- **TrueNAS (25.04 or newer).** Open **Credentials → Users** and add a user with the **Readonly Admin** role. Sign in as that user, open the menu at the top right, then **My API Keys → Add**, and copy the key: TrueNAS shows it only once. The **Restart** and **Shut down** buttons need the **Full Admin** role instead.
- **Unraid (7.2 or newer).** Open **Settings → Management Access → API Keys**, create a key with the **Viewer** role and copy it.

Then, in DashHub:

1. Turn on **NAS** in **Editor → Extensions** and choose the brand for **NAS 1**.
2. Pick the NAS in the **Address** list, or type its address, like `192.168.1.20`. If you open it with another port in your browser, paste the whole address, like `https://192.168.1.20:5051`.
3. Enter the account and its password for a Synology, the user and the key for a TrueNAS, or the key for an Unraid.
4. A NAS usually comes with a certificate that only it vouches for. If the address is your own NAS on your home network, tick **Accept a self-signed certificate**.
5. NAS 2 to 4 are under **Advanced options**.

There are three widgets. **NAS overview** shows one NAS, or all of them in a list, with the front of the machine and one light per disk. **NAS volumes** shows how full each volume or pool is. **NAS disks** shows each disk with its temperature. When there isn't room for everything, the ones that need a look come first. Tap a widget for the details, the apps and the two power buttons, which ask for a second tap. **Restart or shut down a NAS** is also an action for buttons, and it is marked as sensitive: on a page you import, it stays off until you approve it.

A banner shows once for a damaged volume, a failing or hot disk, or a volume that is almost full. The limits (90 % and 55 °C, 15 °C more for an SSD) are under **Advanced options**. DashHub only looks while a screen shows a NAS. To be told the rest of the time, turn on **Keep checking when no widget shows a NAS**: it then looks every half hour while a screen is on.

Good to know:

- While a widget is shown, DashHub reads the disks every minute, which can keep them from going to sleep. Leave the widget off a page that stays on all night if you want your disks to rest.
- Unraid has no way to let another app restart it or shut it down, so it has no power buttons.
- Apps and containers are listed for TrueNAS and Unraid, not for Synology.
- A NAS that refuses the password is asked again after half an hour, so that it doesn't block your PC. Change the password or another setting to try at once.
- If a Synology did block it, open **Control Panel → Security → Protection** in DSM and remove your PC from the block list.

The password and the keys stay on this PC and only go to your NAS. DashHub signs out of DSM two minutes after the last look. Nothing goes to an online service, and the serial numbers never reach your screens.

For buttons and automations: `nas.ok`, `nas.trouble` (how many NAS have a problem), `nas.online`, `nas.list.0.pct` (space used), `nas.list.0.temp`, `nas.list.0.health`…
