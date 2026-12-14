# Hosting the customer website on this PC's public IP address

No domain, tunnel or hosting service. The gateway container (`nginx`) serves the website on ports 80 and 443.
Addresses come from `.env` (`PUBLIC_IP`, `LAN_IP`, `PUBLIC_BIND`); this file uses `<PUBLIC_IP>` and `<LAN_IP>`
because the repository is public.

## What visitors get

| State | Port 80 | Port 443 |
|---|---|---|
| No certificate yet | Website with general content only. Listings, uploaded photos, sign-in and payments are refused (403). | Nothing |
| Certificate issued | Redirects to HTTPS (certificate checks are still answered) | The full website |

Chrome and Edge show a warning page before loading a plain-HTTP public address, so treat HTTP as a setup step, not as
the public site. Admin (`:3000`), the API gateway (`:8000`), the local website (`:4000`), MongoDB and all services
are reachable from this PC only. Admin APIs and `delete_user` answer 404 from outside (`docker/nginx/public/routes.conf`).

## Before you open it to the internet

1. **Public IP or CGNAT.** Open your router's status page and read its WAN IP. If it is not `<PUBLIC_IP>` (for example
   it starts with `10.`, `100.64.`-`100.127.`, `172.16.`-`172.31.` or `192.168.`), the provider shares the address and
   port forwarding on your router will not be enough: ask them for a public or static IPv4 address.
2. **Anyone can change listings.** Customer APIs have no server-side sign-in check: they trust the `user_id` sent by the
   caller. Over HTTPS, someone who knows a listing or user ID could edit or delete it, or read its enquiries. Payment
   and receipt APIs are protected. Listing answers also include the owner's e-mail address.
3. **Mobile OTP** is off in production mode (the 2Factor setup is for local testing only). Configure MSG91 or Twilio in
   Admin, or visitors must use e-mail sign-in.

## Steps

Run in PowerShell from the project folder.

1. Keep the PC awake. On a Modern Standby PC the screen turning off is already standby, which pauses desktop
   programs, so switch off both timers: `powercfg /change monitor-timeout-ac 0` and
   `powercfg /change standby-timeout-ac 0` (lower the brightness instead). Keep the lid open, the PC on mains power and
   Docker Desktop running (enable "Start Docker Desktop when you sign in").
2. Router: reserve `<LAN_IP>` for this PC (DHCP reservation), then add two port forwards and nothing else:

   | External port | Internal address | Internal port | Protocol |
   |---|---|---|---|
   | 80 | `<LAN_IP>` | 80 | TCP |
   | 443 | `<LAN_IP>` | 443 | TCP |

   No DMZ. Do not forward 3000, 4000, 8000 or 27017. Turn off the router's own remote administration on 80/443.
3. Firewall (PowerShell **as Administrator**): `.\scripts\windows-firewall.ps1`
4. `.\scripts\public-site.ps1 expose`
5. `.\scripts\public-site.ps1 check` asks outside servers whether the site answers. Do not continue until they do.
6. `.\scripts\public-site.ps1 issue -DryRun -AcceptTerms`, then `.\scripts\public-site.ps1 issue -AcceptTerms`.
   `-AcceptTerms` means you agree to the [Let's Encrypt Subscriber Agreement](https://letsencrypt.org/repository/).
7. `.\scripts\public-site.ps1 schedule`. IP certificates last about 6 days, so renewal has to run by itself.
8. In `.env` set `PUBLIC_SITE_URL=https://<PUBLIC_IP>`, then `docker compose up -d`.
9. Google Maps: if the key is restricted by website, add `https://<PUBLIC_IP>/*` in Google Cloud Console.
10. Test from a phone on mobile data (Wi-Fi off): `https://<PUBLIC_IP>`.

## Turning it off

```powershell
.\scripts\public-site.ps1 private          # reachable from this PC only
.\scripts\public-site.ps1 unschedule
.\scripts\windows-firewall.ps1 -Remove     # as Administrator
```

Also delete the two port forwards on the router.

## If the public IP changes

Update `PUBLIC_IP`, `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS` and `PUBLIC_SITE_URL` in `.env`,
run `docker compose up -d`, then `issue -AcceptTerms` again. Ask your provider for a static address to avoid this.

## Tests

```powershell
python tests/public_site/e2e_public_site.py --ip <PUBLIC_IP>                   # this PC, no exposure needed
python tests/public_site/e2e_public_site.py --ip <PUBLIC_IP> --https           # after the certificate
python tests/public_site/e2e_public_site.py --ip <PUBLIC_IP> --https --from-outside   # on another network
```

The website calls its API on its own address, so no `localhost` URL is built into it. After the website starts calling
a new API, add the route to `docker/nginx/public/routes.conf`, or outside visitors get 404.
