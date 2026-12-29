---
title: RSS feeds
description: Show the latest headlines of your RSS and Atom feeds.
order: 350
---

# RSS feeds

The latest headlines from RSS and Atom feeds, newest first.

Under **Editor → Extensions → RSS feeds**, add one feed per row, with a name if you want one and the feed's link. Add the **Headlines** widget, for every feed or one of them, and tap a headline to open the article in the PC's browser. The PC downloads each feed every 15 minutes (you can change this), and asks the site whether anything changed so an unchanged feed isn't downloaded again. A feed that fails waits twice as long before each new try, up to 6 hours. `rss.count` counts the headlines and `rss.errors` the feeds that can't be read.
