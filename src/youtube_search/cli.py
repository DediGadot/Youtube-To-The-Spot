"""
Command-line interface for YouTube Education Pipeline.

Simple, straightforward CLI that actually works. No bullshit.
"""

import sys
import typer
from typing import Optional
from loguru import logger
from youtube_search.pipeline import process_request
from youtube_search.query_parser import QueryParseError
from youtube_search.video_finder import VideoNotFoundError, QuotaExceededError
from youtube_search.timestamp_analyzer import TranscriptUnavailableError, LowConfidenceError

app = typer.Typer(help="Find exact timestamps in YouTube tutorial videos")


@app.command()
def search(
    query: str = typer.Argument(..., help="What you want to learn (e.g., 'fix bike chain')"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show detailed logs"),
):
    """
    Search for a YouTube tutorial and get the exact timestamp where instruction starts.

    Examples:
        youtube-search "fix bike chain"
        youtube-search "make pad thai"
        youtube-search "replace brake pads" --verbose
    """
    if not verbose:
        # Suppress logs unless verbose mode
        logger.remove()
        logger.add(sys.stderr, level="WARNING")

    typer.echo(f"Searching for: {query}")
    typer.echo("─" * 60)

    try:
        result = process_request(query)

        # Check if this is a demonstration result with multiple options
        intent = result.get('intent', 'instructional')
        has_alternatives = 'urls' in result and len(result['urls']) > 1

        if intent in ['demonstration', 'showcase'] and has_alternatives:
            # Demonstration result with multiple timestamp options
            typer.secho("\n✓ Found demonstration video!", fg=typer.colors.GREEN, bold=True)
            typer.echo(f"\nVideo: {result['title']}")
            typer.echo(f"Channel: {result['channel']}")
            typer.echo(f"Confidence: {result['confidence']:.2f}")
            if result['cached']:
                typer.secho("(cached result)", fg=typer.colors.BLUE)

            typer.echo("\n📍 Key moments:")
            for url_info in result['urls']:
                minutes = url_info['timestamp'] // 60
                seconds = url_info['timestamp'] % 60
                time_str = f"{minutes}:{seconds:02d}" if minutes > 0 else f"{seconds}s"
                typer.echo(f"  {url_info['label']:20s} {time_str:>8s}")
                typer.echo(f"    {url_info['url']}")

            if result.get('note'):
                typer.echo(f"\nNote: {result['note']}")
        else:
            # Instructional result with single timestamp
            typer.secho("\n✓ Found it!", fg=typer.colors.GREEN, bold=True)
            typer.echo(f"\nVideo: {result['title']}")
            typer.echo(f"Channel: {result['channel']}")
            typer.echo(f"Timestamp: {result['timestamp']}s")
            typer.echo(f"Confidence: {result['confidence']:.2f}")
            if result['cached']:
                typer.secho("(cached result)", fg=typer.colors.BLUE)

            typer.echo(f"\n{result['video_url']}")

            if intent in ['demonstration', 'showcase']:
                typer.echo("\n↑ Click to jump to the example")
            else:
                typer.echo("\n↑ Click to jump directly to the instruction")

            if result.get('note'):
                typer.echo(f"\nNote: {result['note']}")

    except QueryParseError as e:
        typer.secho(f"\n✗ Can't understand your query: {e}", fg=typer.colors.RED, err=True)
        typer.echo("Try being more specific about what you want to learn.", err=True)
        sys.exit(1)

    except VideoNotFoundError as e:
        typer.secho(f"\n✗ No videos found: {e}", fg=typer.colors.RED, err=True)
        typer.echo("Try different search terms.", err=True)
        sys.exit(1)

    except TranscriptUnavailableError as e:
        error_str = str(e)

        # Check if it's bot detection
        if "bot" in error_str.lower() or "sign in" in error_str.lower():
            typer.secho(f"\n✗ Bot detection triggered", fg=typer.colors.RED, err=True, bold=True)
            typer.echo("\nYouTube is blocking requests from your IP (cloud server detected).", err=True)
            typer.echo("\n🔧 Fix: Use cookie authentication", err=True)
            typer.echo("  1. Export browser cookies (see COOKIES_GUIDE.md)", err=True)
            typer.echo("  2. Set COOKIE_FILE=/path/to/cookies.txt in .env", err=True)
            typer.echo("  3. Run youtube-search again", err=True)
            typer.echo("\nQuick guide: https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp", err=True)
        else:
            typer.secho(f"\n✗ Video has no captions: {error_str}", fg=typer.colors.RED, err=True)
            typer.echo("We need captions to find timestamps. Try another search.", err=True)
        sys.exit(1)

    except LowConfidenceError as e:
        typer.secho(f"\n✗ Couldn't find a clear instruction start: {e}", fg=typer.colors.RED, err=True)
        typer.echo("The video might not be a clear tutorial. Try another search.", err=True)
        sys.exit(1)

    except QuotaExceededError as e:
        typer.secho(f"\n✗ API quota exceeded: {e}", fg=typer.colors.RED, err=True)
        typer.echo("YouTube API quota exhausted. Try again tomorrow.", err=True)
        sys.exit(1)

    except ValueError as e:
        if "OPENAI_API_KEY" in str(e) or "YOUTUBE_API_KEY" in str(e):
            typer.secho(f"\n✗ Missing API keys", fg=typer.colors.RED, err=True, bold=True)
            typer.echo("\nYou need to set up your API keys first:", err=True)
            typer.echo("  1. Copy .env.example to .env", err=True)
            typer.echo("  2. Get OpenAI API key: https://platform.openai.com/api-keys", err=True)
            typer.echo("  3. Get YouTube API key: https://console.cloud.google.com/apis/credentials", err=True)
            typer.echo("  4. Add both keys to your .env file", err=True)
            sys.exit(1)
        raise

    except Exception as e:
        typer.secho(f"\n✗ Unexpected error: {e}", fg=typer.colors.RED, err=True)
        if verbose:
            raise
        sys.exit(1)


@app.command()
def version():
    """Show version information."""
    typer.echo("YouTube Education Pipeline v0.1.0")
    typer.echo("Phase 1 MVP - Core pipeline implementation")


@app.command()
def check():
    """Check if API keys are configured correctly."""
    typer.echo("Checking configuration...")
    typer.echo("─" * 60)

    try:
        from youtube_search.config import OPENAI_API_KEY, YOUTUBE_API_KEY

        # Check OpenAI key
        if not OPENAI_API_KEY or OPENAI_API_KEY == "sk-your-key-here":
            typer.secho("✗ OPENAI_API_KEY not configured", fg=typer.colors.RED)
            typer.echo("  Get one at: https://platform.openai.com/api-keys")
        else:
            typer.secho("✓ OPENAI_API_KEY configured", fg=typer.colors.GREEN)

        # Check YouTube key
        if not YOUTUBE_API_KEY or YOUTUBE_API_KEY == "AIza-your-key-here":
            typer.secho("✗ YOUTUBE_API_KEY not configured", fg=typer.colors.RED)
            typer.echo("  Get one at: https://console.cloud.google.com/apis/credentials")
        else:
            typer.secho("✓ YOUTUBE_API_KEY configured", fg=typer.colors.GREEN)

        # Check if .env exists
        import os
        if os.path.exists(".env"):
            typer.secho("✓ .env file exists", fg=typer.colors.GREEN)
        else:
            typer.secho("✗ .env file not found", fg=typer.colors.RED)
            typer.echo("  Copy .env.example to .env and add your keys")

    except Exception as e:
        typer.secho(f"✗ Configuration error: {e}", fg=typer.colors.RED)
        sys.exit(1)


if __name__ == "__main__":
    app()
