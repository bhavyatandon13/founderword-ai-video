"""Make a short audio sample for each candidate voice: python voices.py "text to read" """
import asyncio, sys, edge_tts
TEXT = " ".join(sys.argv[1:]) or "Why does one chai cost ten rupees? The answer will surprise you."
VOICES = ["en-US-AndrewNeural", "en-US-AriaNeural", "en-US-GuyNeural", "en-GB-RyanNeural",
          "en-IN-NeerjaNeural", "en-IN-PrabhatNeural", "en-AU-WilliamNeural"]
async def main():
    for v in VOICES:
        await edge_tts.Communicate(TEXT, v, rate="+8%").save(f"samples/{v}.mp3")
        print("saved", v)
asyncio.run(main())
