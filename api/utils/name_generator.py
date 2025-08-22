import random

def generate_random_name(num_letters=10):
    """
    Generate a semi-random pronounceable name based on the Perl randomName.pl logic.

    Args:
        num_letters (int): Target length of the name (default: 10)

    Returns:
        str: A pronounceable random name
    """
    word_starts = [
        "ag", "ar", "br", "bl", "bw", "ch", "cl", "cr", "cw", "cy", "dr", "dw", "dl", "dr",
        "en", "et", "fl", "fr", "gl", "gr", "gh", "gw", "ha", "ib", "il", "ir", "kl", "kr",
        "tr", "tw", "ph", "pl", "pr", "ps", "qu", "rh", "sl", "sr", "st", "th", "tr", "wr"
    ]

    wah_mids = [
        "ai", "al", "ao", "ar", "au", "ay", "ea", "ei", "eo", "er", "eu", "ey", "ia", "io",
        "ir", "oa", "oi", "oo", "or", "ou", "ur", "ui", "ua", "uo", "oy", "ya", "ye", "yi",
        "yo", "yu"
    ]

    chk_mids = [
        "bb", "ch", "ck", "cr", "dd", "dr", "ff", "fr", "gg", "gh", "gr", "kl", "kr", "lm",
        "ld", "mn", "mm", "nb", "nd", "nn", "ns", "ph", "pr", "pt", "qu", "rb", "rg", "rr",
        "rs", "ss", "st", "th", "tt", "tr", "vr", "wr", "xx", "zr"
    ]

    word_ends = [
        "b", "bs", "ck", "cs", "ct", "dd", "ds", "gh", "ght", "lc", "le", "lf", "lm", "lp",
        "ls", "lt", "lv", "ly", "mb", "me", "mm", "nf", "ng", "nk", "ns", "pp", "ps", "rs",
        "rt", "sh", "st", "th", "ph"
    ]

    # Start with a random word start
    ret_word = random.choice(word_starts)

    # Add middle sections until we're within 6 characters of target length
    while len(ret_word) < num_letters - 6:
        ret_word += random.choice(wah_mids) + random.choice(chk_mids)

    # Add final vowel + ending
    ret_word += random.choice(wah_mids) + random.choice(word_ends)

    # If still too short, add smart letters
    if len(ret_word) < num_letters:
        ret_word = add_smart_letters(ret_word, num_letters - len(ret_word))

    return ret_word

def add_smart_letters(word, num_letters):
    """
    Add letters to the end of word trying to maintain pronounceability.

    Args:
        word (str): The word to extend
        num_letters (int): Number of letters to add

    Returns:
        str: Extended word
    """
    vowels = "aeiou"
    consonants = "bcdfghjklmnpqrstvwxyz"

    for _ in range(num_letters):
        if ends_in_vowel(word):
            word += random.choice(consonants)
        else:
            word += random.choice(vowels)

    return word

def ends_in_vowel(word):
    """
    Check if the word ends in a vowel.

    Args:
        word (str): Word to check

    Returns:
        bool: True if word ends in vowel
    """
    if not word:
        return False
    return word[-1].lower() in "aeiou"