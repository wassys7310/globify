"""One password policy for registration, admin-set passwords and password changes."""
import re

MIN_LENGTH = 8
MAX_LENGTH = 128

# A short list of the most common passwords that still pass the letter+digit rule.
COMMON = {
    "password1", "password123", "passw0rd", "qwerty123", "abc12345", "abcd1234", "1q2w3e4r", "qwerty12",
    "iloveyou1", "welcome1", "welcome123", "letmein1", "admin123", "monkey123", "dragon123", "football1",
    "baseball1", "sunshine1", "princess1", "trustno1", "changeme1", "student1", "student123", "studypath1", "globify1", "globify123",
    "12345678a", "a12345678", "123456789a", "password2026", "summer2026", "winter2026",
}


def problems(password, *, email=None, name=None):
    """Return a user-facing reason the password is too weak, or None if it is acceptable."""
    value = password or ""
    if len(value) < MIN_LENGTH:
        return f"Use at least {MIN_LENGTH} characters."
    if len(value) > MAX_LENGTH:
        return f"Use at most {MAX_LENGTH} characters."
    if not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value):
        return "Use at least one letter and one number."
    lowered = value.lower()
    if lowered in COMMON:
        return "This password is too common. Choose something less predictable."
    local = (email or "").split("@")[0].lower()
    if len(local) >= 4 and local in lowered:
        return "Don't include your email address in your password."
    for part in (name or "").lower().split():
        if len(part) >= 4 and part in lowered:
            return "Don't include your name in your password."
    return None
