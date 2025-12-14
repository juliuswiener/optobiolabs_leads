# ORCID API Integration Guide

**Current Status**: Using Public API (24 req/sec, no auth required)
**Your Credentials**: Public API credentials (`APP-ROZ7SDYCZ2J0276D`)

---

## Quick Comparison

| Feature | Public API (Current) | Member API (Paid) | 3-Legged OAuth |
|---------|---------------------|-------------------|----------------|
| **Rate Limit** | 24 req/sec | 40-60 req/sec | 40-60 req/sec |
| **Cost** | Free | $$$$ (institutional) | Free (if Member) |
| **Authentication** | None needed | Client credentials | User authorization |
| **Data Access** | Public profiles | Public + trusted | Public + private |
| **Setup** | ✅ Done | Need membership | Complex workflow |
| **Batch Processing** | ✅ Works | ✅ Works | ❌ Not suitable |
| **Your Use Case** | ✅ Perfect fit | Overkill | Won't work |

**Recommendation**: **Stick with Public API** unless you're processing >2,000 ORCIDs/minute.

---

## Option 1: Public API (Current Setup) ✅

### What You Get
- **24 requests/second** = 1,440/minute = 86,400/hour
- Access to all public ORCID data (person, works, employments, education)
- No authentication required
- No cost
- Already working!

### When It's Enough
- Processing <2,000 researchers per minute
- Only need public profile data
- Don't want to pay for membership

### Current Implementation
```python
# Automatically uses Public API (no auth)
from operations.orcid_enrichment import ORCIDEnricher

enricher = ORCIDEnricher()  # No credentials needed
person = enricher.get_person('0000-0001-2345-6789')
```

**Status**: ✅ **Working perfectly**

---

## Option 2: Member API with Client Credentials

### What You Need
1. **ORCID Institutional Membership**
   - Cost: $5,000 - $50,000/year (varies by organization type)
   - Info: https://orcid.org/about/membership/comparison

2. **Member API Credentials**
   - Different from your current `APP-` credentials
   - Provided after joining as member
   - Can access `api.orcid.org` endpoints

### What You Get
- **40-60 requests/second** (varies by tier)
- Access to trusted/private data (if users authorize)
- Priority support
- Advanced analytics

### How to Enable (When You Have Member Credentials)

**1. Update `.env`**:
```bash
# Replace your current credentials with Member credentials
ORCID_CLIENT_ID="your-member-client-id"  # Won't start with APP-
ORCID_CLIENT_SECRET="your-member-secret"
ORCID_USE_MEMBER_API=true  # Enable Member API
```

**2. Code automatically detects and uses Member API**:
```python
# With ORCID_USE_MEMBER_API=true in .env
enricher = ORCIDEnricher(
    client_id=os.getenv("ORCID_CLIENT_ID"),
    client_secret=os.getenv("ORCID_CLIENT_SECRET"),
    use_member_api=True  # Or set ORCID_USE_MEMBER_API=true in .env
)
```

**3. Validation Built-In**:
- If credentials start with `APP-`, automatically falls back to Public API
- Logs warning about credential type mismatch

### When It's Worth It
- Processing >2,000 ORCIDs/minute consistently
- Need access to private/trusted data
- Institutional requirement or partnership

---

## Option 3: 3-Legged OAuth (User Authorization)

### What It Is
User visits a URL → authorizes your app → you get access to their private data

### Why It Won't Work for Your Use Case
❌ **Not suitable for batch processing**:
- Requires web server for OAuth callback
- Each researcher must manually authorize
- Tokens expire (need refresh)
- Can't automate for 1,000s of researchers

### When You'd Use It
- Building a web app where users log in with ORCID
- Researchers voluntarily share their private data
- Writing data to ORCID records (requires user consent)

### Implementation (For Reference Only)

If you really need it, here's the flow:

**1. Create OAuth App** (if you have Member credentials):
- Register at: https://orcid.org/developer-tools
- Set redirect URI: `http://localhost:8080/callback`

**2. Authorization URL**:
```python
import urllib.parse

auth_url = (
    "https://orcid.org/oauth/authorize?"
    f"client_id={client_id}&"
    "response_type=code&"
    "scope=/authenticate&"
    f"redirect_uri={urllib.parse.quote('http://localhost:8080/callback')}"
)

print(f"Visit: {auth_url}")
# User visits URL, authorizes, redirected to callback with code
```

**3. Exchange Code for Token**:
```python
import requests

response = requests.post(
    "https://orcid.org/oauth/token",
    data={
        "client_id": client_id,
        "client_secret": client_secret,
        "grant_type": "authorization_code",
        "code": authorization_code,
        "redirect_uri": "http://localhost:8080/callback"
    }
)

token_data = response.json()
access_token = token_data["access_token"]
orcid = token_data["orcid"]  # User's ORCID
```

**4. Use Token**:
```python
# Can now access user's private data
response = requests.get(
    f"https://api.orcid.org/v3.0/{orcid}/person",
    headers={"Authorization": f"Bearer {access_token}"}
)
```

**Problem**: You'd need to do this for EVERY researcher. Not scalable.

---

## Rate Limit Math

### Current Setup (Public API)
- **24 req/sec** × 60 sec = **1,440 requests/minute**
- **1,440/min** × 60 min = **86,400 requests/hour**

**With 4 API calls per researcher** (person, works, employments, educations):
- Can process **21,600 researchers/hour**
- **518,400 researchers/day**

### Member API
- **~50 req/sec** (average) = **3,000/minute** = **180,000/hour**
- Can process **45,000 researchers/hour**
- **1,080,000 researchers/day**

### Do You Need Member API?
Ask yourself:
- Do you have >500,000 researchers to process?
- Do you need to process them all in <24 hours?
- Is 2.4x speed improvement worth $5K-$50K/year?

**For most use cases: NO**

---

## Recommendations

### For Your Current Scale (74 leads, 41 researchers)

✅ **Stick with Public API**
- Current setup works perfectly
- Rate limits are MORE than sufficient
- Free forever
- No changes needed

### If You Scale to 10K+ Researchers

✅ **Still use Public API**
- Can process 21,600/hour
- 10K researchers = ~28 minutes
- Completely free

### If You Scale to 100K+ Researchers AND Need Daily Updates

⚠️ **Consider Member API**
- Public API: ~4.6 hours to process 100K
- Member API: ~2.2 hours to process 100K
- Is 2.4 hours/day time savings worth $5K-$50K/year?

### If You're Building a Web App

💡 **Consider 3-legged OAuth**
- Users can log in with ORCID
- Access to private data (with consent)
- Good user experience for opt-in features

---

## Current Implementation Status

✅ **Working**:
- Public API integration
- Automatic fallback if Member credentials detected
- Built-in credential validation
- Environment variable configuration

🔧 **To Enable Member API** (when you get credentials):
1. Update `.env` with Member credentials (non-`APP-` prefix)
2. Set `ORCID_USE_MEMBER_API=true`
3. Restart your application

📝 **Files Modified**:
- `src/operations/orcid_enrichment.py` - Added `use_member_api` parameter
- `src/operations/academic_scraping.py` - Reads `ORCID_USE_MEMBER_API` from env

---

## Testing Your Setup

```bash
# Test current Public API setup
uv run python -c "
from operations.orcid_enrichment import ORCIDEnricher

enricher = ORCIDEnricher()
person = enricher.get_person('0000-0001-8264-2450')

if person:
    print('✅ ORCID integration working!')
    name = person.get('name', {})
    print(f'Name: {name.get(\"given-names\", {}).get(\"value\")} {name.get(\"family-name\", {}).get(\"value\")}')
else:
    print('❌ ORCID integration failed')
"
```

**Expected Output**:
```
✅ ORCID integration working!
Name: Junli Liu
```

---

## Summary

| Your Question | Answer |
|--------------|---------|
| **Can I use Member API?** | Not with current `APP-` credentials |
| **How to get Member API?** | Join ORCID as institutional member ($$$) |
| **Do I need Member API?** | No - Public API handles 21,600 researchers/hour |
| **How to enable when I get it?** | Set `ORCID_USE_MEMBER_API=true` in `.env` |
| **Should I implement 3-legged OAuth?** | No - not suitable for batch processing |
| **Is current setup good enough?** | **Yes! ✅** Public API is perfect for your use case |

**Bottom Line**: Your current Public API setup is **excellent** for research lead generation. Only consider upgrading if you're processing >100K researchers daily AND time-to-process is business-critical.
