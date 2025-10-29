#!/bin/bash
#
# Run all component validations
# Simple, straightforward, no bullshit
#

set -e  # Exit on first error

echo "YouTube Education Pipeline - Component Validation"
echo "=================================================="
echo ""

FAILED=0

# Function to run validation
run_validation() {
    local component=$1
    local file=$2

    echo "Testing: $component"
    echo "---"

    if uv run "$file"; then
        echo "✓ $component validation passed"
    else
        echo "✗ $component validation failed"
        FAILED=$((FAILED + 1))
    fi
    echo ""
}

# Run all validations
run_validation "Configuration" "src/youtube_search/config.py"
run_validation "Cache" "src/youtube_search/cache.py"
run_validation "Query Parser" "src/youtube_search/query_parser.py"
run_validation "Video Finder" "src/youtube_search/video_finder.py"
run_validation "Timestamp Analyzer" "src/youtube_search/timestamp_analyzer.py"
run_validation "Pipeline" "src/youtube_search/pipeline.py"

echo "=================================================="
if [ $FAILED -eq 0 ]; then
    echo "✓ All validations passed"
    exit 0
else
    echo "✗ $FAILED validation(s) failed"
    exit 1
fi
