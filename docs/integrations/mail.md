---
title: Mail
description: Show how many unread emails wait in up to three accounts.
order: 340
---

# Mail

Shows how many unread emails wait in up to three accounts. Counts only: DashHub never opens a message and never marks anything as read.

1. Turn on **Mail** in **Editor → Extensions**.
2. Pick your mail service (Gmail, Outlook and Hotmail, iCloud, Yahoo, Fastmail or Other) and enter your address in **User name**. **Other** also needs the **IMAP server** of your mail service. **Second account** and **Third account** add the others.
3. In **Password**, enter an **app password**, not your usual password. It's a separate password you make for one app, and these services refuse your usual one from other apps:
    - **Gmail:** turn on 2-Step Verification in your Google account, then make one at myaccount.google.com/apppasswords.
    - **iCloud:** account.apple.com, **Sign-In and Security**, **App-Specific Passwords**.
    - **Yahoo:** **Account security**, **Generate app password**.
    - **Fastmail:** **Settings**, **Privacy & Security**, **App passwords**.
    - **Outlook and Hotmail:** Microsoft has turned this off for most accounts and DashHub can't use Microsoft's own sign-in, so it may not work.
4. Add the **Unread mail** widget (or **Mail by account** for one count per account). To open your mailbox from a button, add the **Open a file, folder or website** action with your webmail address.

The password stays on this PC, and the connection to your mail service is encrypted. Screens only show the account's name and its counts, never your address. If the password is refused, DashHub stops trying until you change the password or another setting of the extension.
