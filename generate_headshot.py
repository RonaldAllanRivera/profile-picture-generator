import argparse
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv
import replicate
import requests

# -----------------------------
# Config
# -----------------------------
MODEL_SLUG = "tencentarc/photomaker"
# A known good version at time of writing. We'll try this first, then fall back to latest.
FALLBACK_VERSION_ID = "ec21add1fbbe49f58c1bff41de81c8bd0aa4267eb74019e6a67b5ed871cf86c9"

DEFAULT_POSITIVE_PROMPT = (
    "professional corporate headshot, black suit, white shirt, studio lighting, "
    "white seamless background, upper body, hands on hips, natural skin, photorealistic, sharp details"
)
DEFAULT_NEGATIVE_PROMPT = (
    "blurry, extra fingers, deformed hands, low-res, artifacts, over-saturated, cartoon, painting"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a professional-looking headshot using Replicate's PhotoMaker API"
    )
    parser.add_argument(
        "--input",
        "-i",
        required=True,
        help="Path to your face photo (the face should occupy most of the image)",
    )
    parser.add_argument(
        "--output",
        "-o",
        default="outputs",
        help="Directory to save generated images (default: outputs)",
    )
    parser.add_argument(
        "--num-outputs",
        type=int,
        default=4,
        help="Number of images to generate (default: 4)",
    )
    parser.add_argument(
        "--steps",
        type=int,
        default=30,
        help="Sampling steps if supported by the model (default: 30)",
    )
    parser.add_argument(
        "--guidance",
        type=float,
        default=5.5,
        help="Guidance scale if supported by the model (default: 5.5)",
    )
    parser.add_argument(
        "--prompt",
        default=DEFAULT_POSITIVE_PROMPT,
        help="Positive text prompt",
    )
    parser.add_argument(
        "--negative-prompt",
        default=DEFAULT_NEGATIVE_PROMPT,
        help="Negative text prompt (if supported)",
    )
    parser.add_argument(
        "--version",
        default=None,
        help="Specific model version ID. If omitted, try fallback then latest",
    )
    return parser.parse_args()


def ensure_api_token() -> str:
    load_dotenv()
    token = os.getenv("REPLICATE_API_TOKEN")
    if not token:
        print("ERROR: REPLICATE_API_TOKEN is not set. Put it in a .env file or your environment.")
        print("Create .env with: REPLICATE_API_TOKEN=your_token_here")
        sys.exit(1)
    return token


def get_latest_version_id(client: replicate.Client) -> Optional[str]:
    try:
        model = client.models.get(MODEL_SLUG)
        # Most recent version is first in the iterator
        versions = list(model.versions.list())
        if versions:
            return versions[0].id
    except Exception as e:
        print(f"Warning: could not fetch latest version id automatically: {e}")
    return None


def resolve_version_id(client: replicate.Client, explicit_version: Optional[str]) -> str:
    if explicit_version:
        return explicit_version
    # Try fallback first
    if FALLBACK_VERSION_ID:
        return FALLBACK_VERSION_ID
    # Else try to fetch latest
    latest = get_latest_version_id(client)
    if latest:
        return latest
    raise RuntimeError("Unable to resolve a model version ID for photomaker.")


def fetch_input_schema(token: str, version_id: str) -> Dict[str, Any]:
    # Use HTTP API to get the OpenAPI schema for this version (to adapt to input names)
    url = f"https://api.replicate.com/v1/models/{MODEL_SLUG}/versions/{version_id}"
    headers = {"Authorization": f"Token {token}", "Accept": "application/json"}
    resp = requests.get(url, headers=headers, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    return data.get("openapi_schema", {}).get("components", {}).get("schemas", {}).get("Input", {}).get("properties", {})


def choose_keys_from_schema(properties: Dict[str, Any]) -> Dict[str, str]:
    # Determine the likely input keys based on schema
    keys = {}
    prop_names = set(properties.keys())

    # Images
    if "input_images" in prop_names:
        keys["images_key"] = "input_images"
    elif "input_image" in prop_names:
        keys["images_key"] = "input_image"
    else:
        # Reasonable default many photomaker builds use
        keys["images_key"] = "input_images"

    # Prompt
    if "prompt" in prop_names:
        keys["prompt_key"] = "prompt"
    elif "text_prompt" in prop_names:
        keys["prompt_key"] = "text_prompt"
    else:
        keys["prompt_key"] = "prompt"

    # Negative prompt
    if "negative_prompt" in prop_names:
        keys["neg_prompt_key"] = "negative_prompt"

    # Steps
    for candidate in ["num_steps", "num_inference_steps", "steps"]:
        if candidate in prop_names:
            keys["steps_key"] = candidate
            break

    # Guidance
    for candidate in ["guidance_scale", "guidance", "cfg_scale"]:
        if candidate in prop_names:
            keys["guidance_key"] = candidate
            break

    # Num outputs
    for candidate in ["num_outputs", "num_images"]:
        if candidate in prop_names:
            keys["num_outputs_key"] = candidate
            break

    # Identity and style strength keys (best-effort mapping; set only if present)
    for candidate in [
        "identitynet_strength_ratio",
        "identitynet_strength",
        "id_scale",
        "id_strength",
        "id_strength_ratio",
    ]:
        if candidate in prop_names:
            keys["id_strength_key"] = candidate
            break

    for candidate in [
        "style_strength_ratio",
        "style_strength",
        "style_scale",
        "lora_scale",
    ]:
        if candidate in prop_names:
            keys["style_strength_key"] = candidate
            break

    return keys


def prepare_image_inputs(client: replicate.Client, image_paths: List[Path], token: str) -> List[Any]:
    """Return a list that can be passed to the model's image input. Accepts one or more images.

    Strategy:
    1) Try SDK upload (top-level `replicate.files.upload`).
    2) Try older style `client.files.upload`.
    3) Fallback to providing the local file path; `run_prediction()` will open the file object.
    """
    urls: List[str] = []
    # 1) Try top-level upload per file
    for p in image_paths:
        try:
            with p.open("rb") as f:
                try:
                    file = replicate.files.upload(f)  # type: ignore[attr-defined]
                    urls.append(file.url)
                    continue
                except Exception:
                    pass
        except Exception:
            pass

        # 2) Try client.files.upload (older SDKs)
        try:
            with p.open("rb") as f:
                try:
                    file = client.files.upload(f)  # type: ignore[attr-defined]
                    urls.append(file.url)
                    continue
                except Exception:
                    pass
        except Exception:
            pass

        # 3) Fallback: keep local path string
        urls.append(str(p))

    return urls


def run_prediction(
    client: replicate.Client,
    version_id: str,
    image_refs: List[Any],
    prompt: str,
    negative_prompt: Optional[str],
    num_outputs: int,
    steps: int,
    guidance: float,
    token: str,
    identity_strength: Optional[float] = None,
    style_strength: Optional[float] = None,
) -> List[str]:
    # Inspect schema to produce the correct input dict for this version
    schema_props = fetch_input_schema(token, version_id)
    keys = choose_keys_from_schema(schema_props)

    inputs: Dict[str, Any] = {}
    images_key = keys.get("images_key", "input_images")

    # Prepare image values: accept URLs or local file paths
    opened_files: List[Any] = []
    def to_value(refs: List[Any]):
        vals: List[Any] = []
        for r in refs:
            if isinstance(r, str) and r.startswith("http"):
                vals.append(r)
            else:
                # treat as local path
                p = Path(r)
                f = p.open("rb")
                opened_files.append(f)
                vals.append(f)
        return vals

    image_values = to_value(image_refs)
    if images_key == "input_images":
        inputs[images_key] = image_values
    else:
        inputs[images_key] = image_values[0]

    # Core params
    inputs[keys.get("prompt_key", "prompt")] = prompt

    if negative_prompt and keys.get("neg_prompt_key"):
        inputs[keys["neg_prompt_key"]] = negative_prompt

    if keys.get("steps_key"):
        inputs[keys["steps_key"]] = steps

    if keys.get("guidance_key"):
        inputs[keys["guidance_key"]] = guidance

    if keys.get("num_outputs_key"):
        inputs[keys["num_outputs_key"]] = num_outputs
    else:
        # Some deployments always return one; we just run once per image count request
        pass

    # Optional: identity/style strength
    if identity_strength is not None and keys.get("id_strength_key"):
        inputs[keys["id_strength_key"]] = float(identity_strength)
    if style_strength is not None and keys.get("style_strength_key"):
        inputs[keys["style_strength_key"]] = float(style_strength)

    print("Using inputs:")
    for k, v in inputs.items():
        if isinstance(v, list):
            print(f"  {k}: [list of {len(v)} items]")
        else:
            print(f"  {k}: {v if isinstance(v, (int, float, str)) else type(v)}")

    # Run with replicate client
    version_ref = f"{MODEL_SLUG}:{version_id}"
    try:
        output = client.run(version_ref, input=inputs)
    finally:
        for f in opened_files:
            try:
                f.close()
            except Exception:
                pass

    # Output can be list of URLs or single URL
    if isinstance(output, list):
        return [str(u) for u in output]
    return [str(output)]


def download_images(urls: List[str], out_dir: Path) -> List[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: List[Path] = []
    for idx, url in enumerate(urls, start=1):
        resp = requests.get(url, timeout=120)
        resp.raise_for_status()
        ext = ".png"
        content_type = resp.headers.get("Content-Type", "image/png")
        if "jpeg" in content_type:
            ext = ".jpg"
        out_path = out_dir / f"result_{idx}{ext}"
        with out_path.open("wb") as f:
            f.write(resp.content)
        saved.append(out_path)
    return saved


def main() -> None:
    args = parse_args()
    token = ensure_api_token()

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"ERROR: Input image not found: {input_path}")
        sys.exit(1)

    out_dir = Path(args.output)

    client = replicate.Client(api_token=token)

    version_id = resolve_version_id(client, args.version)

    image_refs = prepare_image_inputs(client, [input_path], token)

    try:
        urls = run_prediction(
            client=client,
            version_id=version_id,
            image_refs=image_refs,
            prompt=args.prompt,
            negative_prompt=args.negative_prompt,
            num_outputs=args.num_outputs,
            steps=args.steps,
            guidance=args.guidance,
            token=token,
            identity_strength=None,
            style_strength=None,
        )
    except Exception as e:
        # As a fallback, try latest version if the first run failed and we weren't already using latest
        print(f"Prediction failed with version {version_id}: {e}")
        latest = get_latest_version_id(client)
        if latest and latest != version_id:
            print(f"Retrying with latest version: {latest}")
            urls = run_prediction(
                client=client,
                version_id=latest,
                image_refs=image_refs,
                prompt=args.prompt,
                negative_prompt=args.negative_prompt,
                num_outputs=args.num_outputs,
                steps=args.steps,
                guidance=args.guidance,
                token=token,
                identity_strength=None,
                style_strength=None,
            )
        else:
            raise

    saved_paths = download_images(urls, out_dir)

    print("Saved:")
    for p in saved_paths:
        print(f" - {p}")


if __name__ == "__main__":
    main()
