# Student Job Bot (Powered by Groq Llama 3 AI)

Scrapes raw job postings from target Telegram public web channels, passes raw text through Meta Llama 3 AI (via Groq API) to extract clean details, drop scam/paid offers, score fresher suitability, and post clean summaries.

## Quick Start (PowerShell)

1. Set your Groq API Key:
   ```powershell
   $env:GROQ_API_KEY="gsk_your_actual_key_here"