"""Which words of a line may be shown (no OCR needed)."""
import pytest

from app.photo_mask import hidden


@pytest.mark.parametrize("line,shown", [
    ("Passport No BX8245 149", "Passport No"),           # one number, split in two by OCR
    ("Bx8245 149", ""), ("A 6201 2345 9", ""),
    ("National ID No 1234567890", "National ID No"), ("মোবাইল নম্বর ০১৭১২", "মোবাইল নম্বর"),
    ("Monthly salary 1500 SAR", "Monthly salary 1500 SAR"), ("বেতন ১৫০০ রিয়াল", "বেতন ১৫০০ রিয়াল"),
    ("Visa expiry 2027-08-30", "Visa expiry 2027-08-30"), ("Total paid 4,50,000 BDT", "Total paid 4,50,000 BDT"),
    ("Licence No RL-9001", "Licence No RL-9001"), ("Contract 24 months 8 hours", "Contract 24 months 8 hours"),
])
def test_line(line, shown):
    ts = line.split(" ")
    assert " ".join(t for t, h in zip(ts, hidden(ts)) if not h) == shown
