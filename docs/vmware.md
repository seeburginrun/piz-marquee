# piz-marquee in a VMware Workstation VM

Use a VM to try piz-marquee, build playlists and test your Home Assistant, Unraid and Tautulli
connections before (or alongside) the Pi.

Raspberry Pi OS Lite is built for ARM and won't boot in VMware Workstation on a normal PC, so the VM
runs **Debian 13 (Trixie)**, the release Pi OS is based on. The same `install.sh` works on both;
on Debian it skips the Pi-only steps (display overlays, `vcgencmd`, backlight).

There are two ways to use the VM:

| | What you get | Good for |
|---|---|---|
| **A. Web only** | The service runs; you watch the board in your PC's browser | Writing playlists, testing sources. Quickest |
| **B. Full kiosk** | Cage + Chromium show the board full screen in the VM window, like the Pi | Testing the kiosk itself, boot behaviour, maintenance buttons |

Both start the same way.

---

## 1. Create the VM

1. Download the Debian 13 **netinst** ISO (amd64) from debian.org.
2. VMware Workstation → **Create a New Virtual Machine** → Typical → choose the ISO.
   - Guest OS: **Linux**, the newest **Debian 64-bit** in the list
   - Name: `pi-marquee-vm`
   - Disk: **16 GB**, single file
3. **Customize Hardware** before finishing:
   - Memory **2048 MB**, Processors **2**
   - Network Adapter: **Bridged** (so it gets a LAN address and can reach Home Assistant and Unraid,
     and you can open the admin page from your PC)
   - Display: tick **Accelerate 3D graphics** (needed for option B)
   - Remove the sound card and printer unless you want the flap clicks
4. Power on.

## 2. Install Debian (minimal)

Choose **Install** (text mode is fine) and accept defaults, except:

- **Hostname:** `pi-marquee-vm`
- **Root password: leave it blank.** Debian then gives your user `sudo` rights, which `install.sh` needs.
- **User:** any name you like. On the Pi it's `pi`.
- **Partitioning:** Guided, use entire disk, all files in one partition.
- **Software selection:** untick *Debian desktop environment* and *GNOME*. Tick only **SSH server**
  and **standard system utilities**.
- Install GRUB to the disk (`/dev/sda`).

Reboot, log in at the console, and note the address:

```bash
ip -br a
```

Optional but recommended (clean shutdowns and time sync from Workstation):

```bash
sudo apt install -y open-vm-tools
```

## 3. Key-only SSH

From your PC (PowerShell, macOS or Linux terminal):

```bash
ssh-keygen -t ed25519 -C "piz-marquee"        # skip if you already have a key
ssh-copy-id youruser@<vm-ip>
```

On Windows without `ssh-copy-id`:

```powershell
type $env:USERPROFILE\.ssh\id_ed25519.pub | ssh youruser@<vm-ip> "mkdir -p ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 700 ~/.ssh && chmod 600 ~/.ssh/authorized_keys"
```

Check you get in **without** a password:

```bash
ssh youruser@<vm-ip>
```

The installer turns off password logins once it sees your key in `authorized_keys`. Do this step
first or it will leave passwords on.

## 4. Copy piz-marquee and install

From your PC:

```bash
scp splitflap.zip youruser@<vm-ip>:~
```

In the VM (over SSH):

```bash
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y unzip git
unzip splitflap.zip
cd pi-marquee
sudo bash install.sh
```

Set the admin password when asked. The installer prints the admin URL at the end.

Now pick your option.

---

## Option A: web only

Stop and disable the kiosk so nothing tries to use the VM's screen:

```bash
sudo systemctl disable --now pi-marquee-kiosk
sudo systemctl set-default multi-user.target
```

On your PC open:

- Admin: `http://<vm-ip>:8080/admin` (user `admin`)
- Board: `http://<vm-ip>:8080/board` (same login)

To see it at the Pi screen's size, open the board in a new browser window and size it to about
800×480, or use the browser's device toolbar (F12 → toggle device toolbar → Responsive → 800 × 480).
The live preview on the admin page's **Board** tab is already 800×480 shaped.

Everything except screen brightness and `vcgencmd` works: playlists, preview, quick messages,
sources, logs, restart, update and backup.

## Option B: full kiosk in the VM window

1. Make the VM screen match the Pi's 7" panel:

   ```bash
   sudo nano /etc/default/pi-marquee
   ```

   Uncomment `MARQUEE_MODE=800x480`. If your install doesn't have this line, add it.

2. Restart the kiosk:

   ```bash
   sudo systemctl restart pi-marquee-kiosk
   ```

The VM console window now shows the board full screen at 800×480. Click into the window to "tap"
to the next page. Press **Ctrl+Alt** to release the mouse.

**If the VM window stays black or the kiosk keeps restarting** (`journalctl -u pi-marquee-kiosk -b`),
the VM's 3D acceleration isn't working with Cage. Switch to software rendering. In
`/etc/default/pi-marquee` uncomment:

```bash
WLR_RENDERER=pixman
WLR_NO_HARDWARE_CURSORS=1
MARQUEE_CHROMIUM_FLAGS=--disable-gpu
```

then `sudo systemctl restart pi-marquee-kiosk`. Animation will be a bit less smooth than on the Pi.
Also check **VM → Settings → Display → Accelerate 3D graphics** is ticked and the VM was powered off
when you changed it.

To get a login prompt in the VM window while the kiosk runs, hold **Ctrl+Alt**, tap **Space**, then press
**F2** while still holding Ctrl+Alt (Workstation keeps plain Ctrl+Alt for itself). The same with **F1**
returns to the board.

## 5. Take a snapshot

Once it works, **VM → Snapshot → Take Snapshot** ("clean install"). You can then break things freely
and roll back.

## Moving to the Pi

Your playlists and settings carry straight over:

1. Admin page → **Maintenance → Download config backup** on the VM.
2. Unzip it on your PC and copy the files into `/opt/pi-marquee/config/` on the Pi
   (`scp -r * pi@splitflap.local:/opt/pi-marquee/config/`), or paste each file into the Pi's
   admin **Content** editor.
3. Re-check `settings.yaml` on the Pi: keep 16×6 for the 7" screen.

The admin password isn't in the backup; set it on the Pi with `sudo pi-marquee-passwd`.

## What differs from the Pi

| | VM (Debian) | Pi (Pi OS Lite) |
|---|---|---|
| Screen size | Whatever you set with `MARQUEE_MODE` | 800×480, automatic |
| Brightness / screen off | Shows "n/a" | Works |
| CPU temperature, under-voltage | "?" / "n/a" | Works |
| Touch | Mouse click | Tap |
| Everything else | Same | Same |
