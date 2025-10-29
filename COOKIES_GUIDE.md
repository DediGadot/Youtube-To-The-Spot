# Cookie Authentication Guide

If you're running this on a cloud server and getting "Sign in to confirm you're not a bot" errors, you need to provide YouTube cookies for authentication.

## Quick Setup (5 minutes)

### 1. Install Browser Extension

**Chrome/Edge:**
- Install: [Get cookies.txt LOCALLY](https://chrome.google.com/webstore/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc)

**Firefox:**
- Install: [cookies.txt](https://addons.mozilla.org/en-US/firefox/addon/cookies-txt/)

### 2. Export YouTube Cookies

1. Visit youtube.com in your browser
2. Make sure you're logged in (optional, but helps)
3. Click the extension icon
4. Click "Export" or "Get cookies.txt"
5. Save file as `cookies.txt`

### 3. Configure Pipeline

```bash
# Option 1: Set environment variable
export COOKIE_FILE="/path/to/cookies.txt"
youtube-search "fix bike chain"

# Option 2: Add to .env file
echo 'COOKIE_FILE="/path/to/cookies.txt"' >> .env
youtube-search "fix bike chain"
```

### 4. Test It

```bash
youtube-search "fix bike chain"
```

If working, you'll see in logs:
```
TranscriptFetcher initialized with cookie file: /path/to/cookies.txt
Using cookie file: /path/to/cookies.txt
yt-dlp succeeded for video ...
```

## Important Notes

### Security

- **Cookie file contains your session** - Don't share it
- **Don't commit to git** - Already in .gitignore
- **Rotate cookies** - Refresh every few weeks

### Best Practices

1. **Use a dedicated Google account** (not your personal one)
2. **Refresh cookies monthly** - They expire
3. **Monitor usage** - Don't abuse the API
4. **Add delays** - Pipeline already has this built-in

### Cookie Format

The file should look like:
```
# Netscape HTTP Cookie File
.youtube.com	TRUE	/	TRUE	...	VISITOR_INFO1_LIVE	...
.youtube.com	TRUE	/	FALSE	...	PREF	...
```

If it doesn't, the extension exported wrong format.

## Troubleshooting

### "Cookie file not found"

Check path is absolute:
```bash
# Wrong (relative path)
COOKIE_FILE="cookies.txt"

# Right (absolute path)
COOKIE_FILE="/home/user/youtube-search/cookies.txt"
```

### "Still getting bot detection"

1. Cookies might be expired - Re-export them
2. YouTube might be rate-limiting - Wait 10 minutes
3. Try from a different IP/network

### "Account banned"

Shouldn't happen with normal usage, but if it does:
- Create new Google account
- Export fresh cookies
- Add random delays between requests

## Alternative: No Cookies Needed

If you don't want to use cookies, you can:

1. **Run locally** (not on cloud server) - Usually works without cookies
2. **Use proxy service** - Phase 2 feature (coming soon)
3. **Use Whisper fallback** - Phase 3 feature (costs money)

## Advanced: Browser-Specific Export

### Chrome DevTools Method

1. Open DevTools (F12)
2. Go to Application → Cookies → https://youtube.com
3. Copy all cookies manually (tedious)
4. Format as Netscape format (see yt-dlp wiki)

**Not recommended** - Use extension instead.

### Firefox Export

1. Type `about:preferences#privacy` in address bar
2. Manage Data → youtube.com
3. Export with cookies.txt extension

## FAQ

**Q: Will this ban my Google account?**
A: No, not with normal usage. We add delays and respect rate limits.

**Q: Can I use my personal Google account?**
A: Yes, but better to use a dedicated account.

**Q: How often do cookies expire?**
A: Usually 30-90 days. Re-export when you get auth errors.

**Q: Do I need to be logged in to YouTube?**
A: Not required, but helps with bot detection.

## Technical Details

**How it works:**
- yt-dlp reads cookies and includes them in HTTP requests
- YouTube sees "authenticated browser" instead of "bot"
- Transcript requests succeed from cloud servers

**What cookies do:**
- Prove you're a "real browser"
- Bypass bot detection
- Don't give account access (read-only)

**Safety:**
- Cookies stored locally
- Not transmitted anywhere except YouTube
- Pipeline doesn't access your account data

---

**Still having issues?** Open an issue on GitHub with:
- Error message
- Whether cookies.txt exists and path
- First line of cookies.txt (redact actual values)
