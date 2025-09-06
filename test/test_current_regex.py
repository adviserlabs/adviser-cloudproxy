#!/usr/bin/env python3
import re

# Current regex pattern from the updated filter  
current_pattern = r"^.*?Job finished \(status: .+?\)\..*$"

# Your exact test case
test_string = "\x1b[0;32m✓ Job finished (status: SUCCEEDED)."

print(f"Testing current pattern: {current_pattern}")
print(f"Test string: {repr(test_string)}")
print()

match = re.search(current_pattern, test_string)
if match:
    print(f"✓ MATCHES: '{match.group()}'")
    filtered = re.sub(current_pattern, "", test_string)
    print(f"After filtering: {repr(filtered)}")
    print(f"Filtered line is empty: {filtered == ''}")
    print(f"Filtered line strip is empty: {filtered.strip() == ''}")
else:
    print("✗ NO MATCH")