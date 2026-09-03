"""
ModelManager - Manages external GGUF model files and lifecycle.

Handles:
- Model discovery and registration in the models directory
- Checksum verification (MD5 / SHA256)
- Model metadata (size, type, quantization level)
- Model selection and activation
- Model updates and cleanup
"""

import os
import hashlib
import json
from pathlib import Path
from typing import Optional, Dict, List
from dataclasses import dataclass, asdict


@dataclass
class ModelInfo:
    """Metadata for a single GGUF model file."""
    filename: str
    path: str
    size_bytes: int
    md5_hash: str
    sha256_hash: str
    model_name: str  # e.g., "Phi-3 Mini", "Llama 2 7B"
    quantization: str  # e.g., "Q4_K_M", "Q5_K_M"
    parameters: str  # e.g., "7B", "13B"
    created_at: str
    metadata_version: int = 1


class ModelManager:
    """
    Manages GGUF model lifecycle: discovery, verification, and activation.

    Models are stored in ~/Library/Application Support/LDM_System/models/
    (or OS-equivalent) as external GGUF files, separate from user data.
    """

    METADATA_FILE = "models_metadata.json"
    BUFFER_SIZE = 65536  # 64KB for streaming hash computation

    def __init__(self, models_dir: Path):
        """
        Initialize ModelManager with a models directory.

        Args:
            models_dir: Path to directory where GGUF models are stored.
        """
        self.models_dir = models_dir
        self.metadata_file = models_dir / self.METADATA_FILE
        self.models_dir.mkdir(parents=True, exist_ok=True)

        # Load existing model metadata
        self._metadata: Dict[str, ModelInfo] = self._load_metadata()

    def _load_metadata(self) -> Dict[str, ModelInfo]:
        """Load model metadata from JSON file."""
        if not self.metadata_file.exists():
            return {}

        try:
            with open(self.metadata_file, "r") as f:
                data = json.load(f)
                return {
                    filename: ModelInfo(**model_data)
                    for filename, model_data in data.items()
                }
        except Exception:
            # Corrupted metadata, start fresh
            return {}

    def _save_metadata(self) -> None:
        """Persist model metadata to JSON file."""
        try:
            data = {
                filename: asdict(info)
                for filename, info in self._metadata.items()
            }
            with open(self.metadata_file, "w") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print(f"Warning: Failed to save model metadata: {e}")

    # =========================================================================
    # MODEL DISCOVERY & SCANNING
    # =========================================================================

    def discover_models(self) -> List[ModelInfo]:
        """
        Scan models directory for GGUF files and update metadata.

        Returns list of discovered ModelInfo objects.
        """
        discovered = []

        for file_path in self.models_dir.glob("*.gguf"):
            if file_path.is_file():
                model_info = self._index_model_file(file_path)
                if model_info:
                    self._metadata[file_path.name] = model_info
                    discovered.append(model_info)

        self._save_metadata()
        return discovered

    def _index_model_file(self, file_path: Path) -> Optional[ModelInfo]:
        """
        Index a single GGUF model file: compute hashes and extract metadata.

        Returns ModelInfo if successful, None otherwise.
        """
        try:
            stat = file_path.stat()
            size_bytes = stat.st_size

            # Compute MD5 and SHA256
            md5, sha256 = self._compute_hashes(file_path)

            # Extract metadata from filename (e.g., "phi-3-mini-4k-Q4_K_M.gguf")
            # For now, use filename as model_name; enhance later with GGUF header parsing
            model_name, quantization, parameters = self._parse_model_filename(
                file_path.stem
            )

            model_info = ModelInfo(
                filename=file_path.name,
                path=str(file_path),
                size_bytes=size_bytes,
                md5_hash=md5,
                sha256_hash=sha256,
                model_name=model_name,
                quantization=quantization,
                parameters=parameters,
                created_at=str(stat.st_ctime),
            )

            return model_info

        except Exception as e:
            print(f"Warning: Failed to index model file {file_path}: {e}")
            return None

    def _compute_hashes(self, file_path: Path) -> tuple[str, str]:
        """
        Compute MD5 and SHA256 hashes of a file (streaming).

        Returns (md5_hex, sha256_hex) tuple.
        """
        md5_hash = hashlib.md5()
        sha256_hash = hashlib.sha256()

        try:
            with open(file_path, "rb") as f:
                while True:
                    chunk = f.read(self.BUFFER_SIZE)
                    if not chunk:
                        break
                    md5_hash.update(chunk)
                    sha256_hash.update(chunk)
        except Exception as e:
            print(f"Warning: Hash computation failed for {file_path}: {e}")

        return md5_hash.hexdigest(), sha256_hash.hexdigest()

    @staticmethod
    def _parse_model_filename(stem: str) -> tuple[str, str, str]:
        """
        Parse GGUF filename to extract model name, quantization, and parameters.

        Examples:
        - "phi-3-mini-4k-Q4_K_M" -> ("Phi-3 Mini", "Q4_K_M", "3.8B")
        - "llama-2-7b-Q5_K_M" -> ("Llama 2", "Q5_K_M", "7B")

        Returns (model_name, quantization, parameters) tuple.
        """
        # Simple heuristic: split by last hyphen followed by Q*
        parts = stem.rsplit("-Q", 1)

        if len(parts) == 2:
            name_part, quant_part = parts
            quantization = f"Q{quant_part}"
        else:
            name_part = stem
            quantization = "unknown"

        # Extract parameters from name (look for size patterns like "7b", "13b")
        parameters = "unknown"
        for token in name_part.split("-"):
            if token[-1:].lower() == "b" and token[:-1].isdigit():
                parameters = token.upper()
                break

        # Format model name: capitalize and replace hyphens with spaces
        model_name = name_part.replace("-", " ").title()

        return model_name, quantization, parameters

    # =========================================================================
    # MODEL QUERIES
    # =========================================================================

    def get_all_models(self) -> List[ModelInfo]:
        """Get list of all discovered models."""
        return list(self._metadata.values())

    def get_model_by_name(self, model_name: str) -> Optional[ModelInfo]:
        """
        Get model by name. Searches by model_name or filename.

        Returns ModelInfo if found, None otherwise.
        """
        for info in self._metadata.values():
            if info.model_name.lower() == model_name.lower():
                return info
            if info.filename.lower() == model_name.lower():
                return info
        return None

    def get_model_by_filename(self, filename: str) -> Optional[ModelInfo]:
        """Get model by exact filename."""
        return self._metadata.get(filename)

    def get_model_path(self, model_name: str) -> Optional[Path]:
        """Get full path to model file by name."""
        info = self.get_model_by_name(model_name)
        if info:
            return Path(info.path)
        return None

    # =========================================================================
    # MODEL VERIFICATION
    # =========================================================================

    def verify_model_integrity(self, filename: str) -> bool:
        """
        Verify model file integrity by recomputing hashes.

        Returns True if checksums match, False if corrupted or missing.
        """
        info = self._metadata.get(filename)
        if not info:
            return False

        try:
            file_path = Path(info.path)
            if not file_path.exists():
                return False

            md5, sha256 = self._compute_hashes(file_path)

            return md5 == info.md5_hash and sha256 == info.sha256_hash

        except Exception:
            return False

    def verify_all_models(self) -> Dict[str, bool]:
        """
        Verify integrity of all known models.

        Returns dict mapping filename -> integrity status.
        """
        results = {}
        for filename in self._metadata.keys():
            results[filename] = self.verify_model_integrity(filename)
        return results

    # =========================================================================
    # MODEL REMOVAL
    # =========================================================================

    def remove_model(self, filename: str) -> bool:
        """
        Remove a model file and its metadata.

        Returns True if successful, False otherwise.
        """
        info = self._metadata.get(filename)
        if not info:
            return False

        try:
            file_path = Path(info.path)
            if file_path.exists():
                file_path.unlink()

            del self._metadata[filename]
            self._save_metadata()
            return True

        except Exception as e:
            print(f"Warning: Failed to remove model {filename}: {e}")
            return False

    def cleanup_missing_models(self) -> List[str]:
        """
        Remove metadata entries for models that no longer exist on disk.

        Returns list of removed model filenames.
        """
        removed = []
        missing = []

        for filename, info in self._metadata.items():
            if not Path(info.path).exists():
                missing.append(filename)

        for filename in missing:
            del self._metadata[filename]
            removed.append(filename)

        if removed:
            self._save_metadata()

        return removed

    # =========================================================================
    # MODEL REGISTRATION
    # =========================================================================

    def register_model(
        self,
        file_path: Path,
        model_name: str,
        quantization: str = "unknown",
        parameters: str = "unknown",
    ) -> Optional[ModelInfo]:
        """
        Manually register a model file.

        Useful when importing models from external sources.

        Returns ModelInfo if successful, None otherwise.
        """
        if not file_path.exists() or not file_path.suffix.lower() == ".gguf":
            return None

        try:
            stat = file_path.stat()
            md5, sha256 = self._compute_hashes(file_path)

            model_info = ModelInfo(
                filename=file_path.name,
                path=str(file_path),
                size_bytes=stat.st_size,
                md5_hash=md5,
                sha256_hash=sha256,
                model_name=model_name,
                quantization=quantization,
                parameters=parameters,
                created_at=str(stat.st_ctime),
            )

            self._metadata[file_path.name] = model_info
            self._save_metadata()

            return model_info

        except Exception as e:
            print(f"Warning: Failed to register model {file_path}: {e}")
            return None

    # =========================================================================
    # STATUS & DIAGNOSTICS
    # =========================================================================

    def get_status(self) -> dict:
        """Get overall model manager status."""
        all_models = self.get_all_models()
        total_size = sum(m.size_bytes for m in all_models)

        return {
            "models_dir": str(self.models_dir),
            "model_count": len(all_models),
            "total_size_bytes": total_size,
            "total_size_gb": round(total_size / (1024**3), 2),
            "models": [
                {
                    "filename": m.filename,
                    "model_name": m.model_name,
                    "quantization": m.quantization,
                    "parameters": m.parameters,
                    "size_mb": round(m.size_bytes / (1024**2), 2),
                }
                for m in all_models
            ],
        }

    def get_model_info_dict(self, filename: str) -> Optional[dict]:
        """Get model info as dictionary."""
        info = self._metadata.get(filename)
        if info:
            return asdict(info)
        return None
