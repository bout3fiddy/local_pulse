"""
Test output directory management utility.

Provides standardized output directory creation and management for all tests.
"""
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional


class TestOutputManager:
    """
    Manages standardized test output directories and file creation.
    
    All test outputs are stored under ./de_onderbuik/tests/outputs/ with
    consistent naming and organization.
    """
    
    def __init__(self):
        """Initialize the output manager."""
        # Base output directory - always relative to tests/ directory
        self.base_output_dir = Path(__file__).parent.parent / "outputs"
        self.base_output_dir.mkdir(exist_ok=True)
        
        # Standard subdirectory structure
        self.subdirectories = {
            # Integration test outputs
            "search": "search",                          # Search functionality tests
            "agents": "agents",                          # Agent integration tests
            "enrichment": "enrichment",                  # Enrichment pipeline tests
            "pipeline": "pipeline",                      # End-to-end pipeline tests
            
            # Functional test outputs  
            "workflows": "workflows",                    # Complete workflow tests
            "multi_event_types": "multi_event_types",   # Multi-event type tests
            
            # Unit test outputs (if needed)
            "unit": "unit",                             # Unit test outputs
            
            # Enrichment run outputs
            "enrichment_runs": "enrichment_runs",       # Individual enrichment runs
            
            # Demo outputs
            "demos": "demos",                           # Demo script outputs
            
            # Temporary outputs
            "temp": "temp"                              # Temporary test files
        }
        
        # Ensure all subdirectories exist
        for subdir in self.subdirectories.values():
            (self.base_output_dir / subdir).mkdir(exist_ok=True)
    
    def get_output_dir(self, category: str, subcategory: Optional[str] = None) -> Path:
        """
        Get a standardized output directory path.
        
        Args:
            category: Main category (e.g., 'search', 'workflows', 'enrichment_runs')
            subcategory: Optional subcategory for further organization
            
        Returns:
            Path object for the output directory
        """
        if category not in self.subdirectories:
            raise ValueError(f"Unknown category: {category}. Available: {list(self.subdirectories.keys())}")
        
        base_path = self.base_output_dir / self.subdirectories[category]
        
        if subcategory:
            base_path = base_path / subcategory
        
        base_path.mkdir(parents=True, exist_ok=True)
        return base_path
    
    def create_timestamped_dir(self, category: str, prefix: str = "") -> Path:
        """
        Create a timestamped directory for test runs.
        
        Args:
            category: Main category for the output
            prefix: Optional prefix for the directory name
            
        Returns:
            Path to the created directory
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        if prefix:
            dir_name = f"{prefix}_{timestamp}"
        else:
            dir_name = timestamp
            
        output_dir = self.get_output_dir(category) / dir_name
        output_dir.mkdir(parents=True, exist_ok=True)
        return output_dir
    
    def create_run_dir(self, test_name: str, entity_id: Optional[str] = None) -> Path:
        """
        Create a directory for an enrichment run.
        
        Args:
            test_name: Name of the test or process
            entity_id: Optional entity identifier
            
        Returns:
            Path to the created run directory
        """
        timestamp = int(datetime.now().timestamp())
        if entity_id:
            run_id = f"run_{timestamp}_{entity_id[:8]}"
        else:
            run_id = f"run_{timestamp}_{test_name}"
            
        run_dir = self.get_output_dir("enrichment_runs") / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        return run_dir
    
    def save_json(self, data: Dict[str, Any], category: str, filename: str, 
                  subcategory: Optional[str] = None) -> Path:
        """
        Save JSON data to a standardized location.
        
        Args:
            data: Data to save as JSON
            category: Output category
            filename: Name of the JSON file (with or without .json extension)
            subcategory: Optional subcategory
            
        Returns:
            Path to the saved file
        """
        if not filename.endswith('.json'):
            filename += '.json'
            
        output_dir = self.get_output_dir(category, subcategory)
        file_path = output_dir / filename
        
        with open(file_path, 'w') as f:
            json.dump(data, f, indent=2)
            
        return file_path
    
    def save_json_with_metadata(self, data: Dict[str, Any], category: str, filename: str,
                               test_name: str, subcategory: Optional[str] = None) -> Path:
        """
        Save JSON data with standardized metadata.
        
        Args:
            data: Data to save
            category: Output category
            filename: Filename
            test_name: Name of the test that generated the data
            subcategory: Optional subcategory
            
        Returns:
            Path to the saved file
        """
        # Add standard metadata
        enriched_data = {
            "metadata": {
                "test_name": test_name,
                "timestamp": datetime.now().isoformat(),
                "output_category": category,
                "subcategory": subcategory
            },
            "data": data
        }
        
        return self.save_json(enriched_data, category, filename, subcategory)
    
    def get_existing_outputs(self, category: str, subcategory: Optional[str] = None) -> list:
        """
        Get list of existing output files in a category.
        
        Args:
            category: Output category
            subcategory: Optional subcategory
            
        Returns:
            List of file paths
        """
        output_dir = self.get_output_dir(category, subcategory)
        return list(output_dir.glob("*.json"))
    
    def cleanup_old_outputs(self, category: str, keep_latest: int = 10):
        """
        Clean up old output files, keeping only the most recent ones.
        
        Args:
            category: Category to clean up
            keep_latest: Number of latest files to keep
        """
        output_dir = self.get_output_dir(category)
        files = sorted(output_dir.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)
        
        for file_path in files[keep_latest:]:
            file_path.unlink()
    
    def get_output_summary(self) -> Dict[str, Any]:
        """
        Get a summary of all test outputs.
        
        Returns:
            Summary dictionary with file counts per category
        """
        summary = {
            "base_directory": str(self.base_output_dir),
            "categories": {}
        }
        
        for category_name, subdir in self.subdirectories.items():
            category_path = self.base_output_dir / subdir
            if category_path.exists():
                json_files = list(category_path.glob("**/*.json"))
                summary["categories"][category_name] = {
                    "path": str(category_path),
                    "file_count": len(json_files),
                    "subdirectories": [d.name for d in category_path.iterdir() if d.is_dir()]
                }
            else:
                summary["categories"][category_name] = {
                    "path": str(category_path),
                    "file_count": 0,
                    "subdirectories": []
                }
        
        return summary


# Global instance for easy import
output_manager = TestOutputManager()


def get_output_dir(category: str, subcategory: Optional[str] = None) -> Path:
    """Convenience function to get output directory."""
    return output_manager.get_output_dir(category, subcategory)


def save_test_output(data: Dict[str, Any], category: str, filename: str,
                    test_name: str, subcategory: Optional[str] = None) -> Path:
    """Convenience function to save test output with metadata."""
    return output_manager.save_json_with_metadata(data, category, filename, test_name, subcategory)


def create_test_run_dir(test_name: str, entity_id: Optional[str] = None) -> Path:
    """Convenience function to create a test run directory."""
    return output_manager.create_run_dir(test_name, entity_id)