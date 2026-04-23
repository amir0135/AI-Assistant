"""Compatibility patch for opentelemetry-semantic-conventions-ai.

This module patches SpanAttributes to add backwards-compatible attributes
that were removed in newer versions but are still used by agent_framework.

Must be imported BEFORE agent_framework to work correctly.

The issue: agent_framework uses SpanAttributes.LLM_REQUEST_MODEL which was
removed in opentelemetry-semantic-conventions-ai >= 0.4.10.
"""

import sys


def patch_semconv_ai() -> bool:
    """Patch SpanAttributes with missing LLM attributes.

    Returns True if patching was successful or not needed.
    """
    print("[otel_compat] Starting patch...", file=sys.stderr, flush=True)

    try:
        # Import the module
        import opentelemetry.semconv_ai as semconv_module

        SpanAttributes = semconv_module.SpanAttributes

        print(
            f"[otel_compat] SpanAttributes type: {type(SpanAttributes)}",
            file=sys.stderr,
            flush=True,
        )

        # Check if already has the attribute
        if hasattr(SpanAttributes, "LLM_REQUEST_MODEL"):
            print(
                "[otel_compat] LLM_REQUEST_MODEL already exists, skipping",
                file=sys.stderr,
                flush=True,
            )
            return True

        # Missing attributes that agent_framework expects
        missing_attrs = {
            "LLM_REQUEST_MODEL": "gen_ai.request.model",
            "LLM_RESPONSE_MODEL": "gen_ai.response.model",
            "LLM_SYSTEM": "gen_ai.system",
            "LLM_REQUEST_MAX_TOKENS": "gen_ai.request.max_tokens",
            "LLM_REQUEST_TEMPERATURE": "gen_ai.request.temperature",
            "LLM_REQUEST_TOP_P": "gen_ai.request.top_p",
            "LLM_TOKEN_TYPE": "gen_ai.token.type",
        }

        patched = []
        for attr, value in missing_attrs.items():
            if not hasattr(SpanAttributes, attr):
                try:
                    # Try normal setattr first
                    setattr(SpanAttributes, attr, value)
                    patched.append(attr)
                except (TypeError, AttributeError) as e:
                    print(
                        f"[otel_compat] setattr failed for {attr}: {e}",
                        file=sys.stderr,
                        flush=True,
                    )
                    # Try modifying type dict directly
                    try:
                        type.__setattr__(SpanAttributes, attr, value)
                        patched.append(attr)
                    except Exception as e2:
                        print(
                            f"[otel_compat] type.__setattr__ also failed: {e2}",
                            file=sys.stderr,
                            flush=True,
                        )

        # Verify the patch worked
        if hasattr(SpanAttributes, "LLM_REQUEST_MODEL"):
            print(
                f"[otel_compat] SUCCESS - Patched: {patched}",
                file=sys.stderr,
                flush=True,
            )
            return True
        else:
            print(
                "[otel_compat] FAILED - LLM_REQUEST_MODEL still missing!",
                file=sys.stderr,
                flush=True,
            )
            # Last resort: create wrapper class
            print(
                "[otel_compat] Trying wrapper class approach...",
                file=sys.stderr,
                flush=True,
            )

            # Create a new class that inherits and adds missing attrs
            class PatchedSpanAttributes(SpanAttributes):
                LLM_REQUEST_MODEL = "gen_ai.request.model"
                LLM_RESPONSE_MODEL = "gen_ai.response.model"
                LLM_SYSTEM = "gen_ai.system"
                LLM_REQUEST_MAX_TOKENS = "gen_ai.request.max_tokens"
                LLM_REQUEST_TEMPERATURE = "gen_ai.request.temperature"
                LLM_REQUEST_TOP_P = "gen_ai.request.top_p"
                LLM_TOKEN_TYPE = "gen_ai.token.type"

            # Replace in module
            semconv_module.SpanAttributes = PatchedSpanAttributes
            print(
                "[otel_compat] Replaced SpanAttributes with patched version",
                file=sys.stderr,
                flush=True,
            )
            return True

    except ImportError as e:
        print(f"[otel_compat] ImportError: {e}", file=sys.stderr, flush=True)
        return False
    except Exception as e:
        print(f"[otel_compat] Error: {e}", file=sys.stderr, flush=True)
        import traceback

        traceback.print_exc()
        return False


# Apply patch on import
_patch_applied = patch_semconv_ai()
