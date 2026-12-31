# OWO DROP for PC

**Send files and notes between your computer and your phones over the Wi-Fi you're already on. No cables, no cloud, no account, no data used.**

The computer side of [OWO DROP](https://github.com/StarScientist7/owo-drop). Part of the **OWO** family, alongside [OWO Planner](https://github.com/StarScientist7/owo-planner), [OWO TIK](https://github.com/StarScientist7/owo-tik), [OWO Buzz](https://github.com/StarScientist7/owo-buzz), [OWO Volt](https://github.com/StarScientist7/owo-volt), [OWO Sentinel](https://github.com/StarScientist7/owo-sentinel), [OWO CONNECT](https://github.com/StarScientist7/owo-connect) and [OWO Match Centre](https://github.com/StarScientist7/DLS-match-centre).

<p align="center"><img src="docs/screens/home.png" width="80%" alt="The radar: phones and computers around yours"></p>

## What it does

- **Devices show up by themselves.** Open OWO DROP on your phone (version 1.2 or newer), or OWO DROP for PC on another computer, on the same Wi-Fi. Each one pops up on the radar around your computer.
- **Drop files.** Drag files onto a device, or click it to choose. They go straight across your Wi-Fi at full speed. **Stop** any time, and **Try again** sends only what didn't land.
- **Add more mid-flight.** Forgot one? Pick it while the others fly: it joins the queue and nobody is asked twice.
- **A fast lane (Linux).** For a big drop your computer can hop onto the phone's own Wi-Fi, then come straight back to yours. It asks first, and ⚙ turns it off.
- **Catch files.** When a phone sends to you, click **Catch them** and the files land in `Downloads/OWO DROP`.
- **History.** Everything you caught and dropped, sorted by who, with search and little pictures. Tick files to drop them again.
- **Drop to any device.** iPhones and other laptops can catch from a link or QR code in their browser, with no app needed.
- **Notes and links.** Click **✎ Send a note instead** to pop text straight onto another screen, ready to copy.
- **Send to several at once.** Tick ◯ on a few devices, then drop once.
- **Trust a phone.** Tick **Trust** when you catch, and that phone's next drops land without asking. Undo any time in ⚙.
- **Meet OWO.** A little pilot flies around the sky while you work. Grab him and fly him yourself.

<p align="center"><img src="docs/screens/history.png" width="80%" alt="History: everything caught and dropped"></p>

## Install (Windows 10 or 11)

Get it from the **[Microsoft Store](https://apps.microsoft.com/detail/9p5vqg7bnbs0)**; the Store keeps it up to date. No Store on your computer? Download **[owo-drop-pc-setup.exe](https://github.com/StarScientist7/owo-drop-pc/releases/latest/download/owo-drop-pc-setup.exe)** and open it. If Windows says it doesn't know the app yet, click **More info → Run anyway**.

## Install (Linux)

1. Download **[owo-drop-pc.deb](https://github.com/StarScientist7/owo-drop-pc/releases/latest/download/owo-drop-pc.deb)**.
2. Double-click it, or run:
   ```
   sudo apt install ./owo-drop-pc.deb
   ```
3. Open **OWO DROP for PC** from your menu.

Works on Ubuntu, Linux Mint, Debian and friends (anything with GTK and WebKit2GTK). Updates arrive inside the app: it tells you when a new version is ready.

### If your firewall asks
OWO DROP for PC listens on your Wi-Fi on UDP port 48080 (to find devices) and TCP port 48081 (to receive files). If you use a firewall such as `ufw`, allow those two ports on your home network.

## Privacy

Your files and notes go straight from one device to the other over your Wi-Fi, and nowhere else. No account, no ads, no location tracking.

So the developer can see how many computers use OWO DROP for PC, the app sends a few **anonymous** numbers to the OWO stats server (Google Firebase):

- a random ID made on first launch (not linked to your name, email or computer)
- once a day: the app version, your country (guessed from the computer's time zone), the system name (for example "Linux Mint 22"), how many times you opened the app, how many drops finished, how long the window was in front, and how it was installed
- while the window is in front: a tiny "I'm here" ping every 3 seconds, so the live count stays accurate (nothing when it's in the background or closed)
- if the app crashes: a short note about what broke in OWO's code, with links, emails, numbers and file paths blanked out first
- friend invites, if you use them: your invite code and a one-way scrambled computer tag, so each computer counts once
- messages you choose to write in ⚙ › *Tell OWO what you think*

File names, file contents, notes and your History list are never sent. History stays in your own settings folder on this computer; **Clear history** empties the list and leaves your files alone. Only the developer can read these numbers. You can switch the anonymous counts off in ⚙. The app also checks GitHub for updates at most every 6 hours (the Store version leaves updates to the Store).

## Support OWO ♥

OWO apps are free, with no ads, made by one person. A tip jar is landing soon. Until then, the best gift is a friend: ⚙ › **Copy invite**.

## Credits

- Window: [pywebview](https://github.com/r0x0r/pywebview) (BSD), bundled with [bottle](https://bottlepy.org) (MIT) and proxy_tools.
- Font: [Fredoka](https://github.com/hafontia/Fredoka-One) by the Fredoka Project Authors (SIL Open Font Licence 1.1).

## Licence

**GNU GPL v3.0**. See [LICENSE](LICENSE).
