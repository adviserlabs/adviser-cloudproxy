def generate_name(number):
    """
    Generate a name from a number using hex conversion and phonetic mapping.

    Args:
        number: int or hex string - the number to convert to a name

    Returns:
        str: Generated name using alternating fricative/wah sounds
    """

    # Convert number to integer first
    if isinstance(number, str) and number.startswith('0x'):
        num_int = int(number, 16)
    elif isinstance(number, str):
        num_int = int(number, 16 if 'x' in number.lower() or any(c in number.lower() for c in 'abcdef') else 10)
    else:
        num_int = number

    # Convert to custom base-64 (where digits increment sequentially)
    def to_base64(num):
        if num == 0:
            return [0]
        digits = []
        while num > 0:
            digits.append(num % 64)
            num //= 64
        return digits

    base64_digits = to_base64(num_int)
    # Use digits in natural order (least significant first, which is what we want)
    digits = base64_digits

    # Base64 character set in order: A-Z, a-z, 0-9, +, /
    b64_chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'

    # 64 name starts, this list is perfectly-ordered (a-z, a-z, a-z, etc)
    name_starts = [
        'alt', 'bre', 'cra', 'der', 'ent', 'fan', 'gri', 'har', 'ind', 'jor', 'kan', 'len', 'mar', 'nan', 'ord', 'pre', 'qua', 'ren', 'sil', 'ter', 'ult', 'van', 'wil', 'xen', 'yon', 'zen',
        'arc', 'bel', 'cor', 'dal', 'eli', 'fel', 'gal', 'hol', 'ise', 'jel', 'kel', 'lor', 'mer', 'nel', 'ore', 'pel', 'que', 'rec', 'sav', 'tal', 'ure', 'vor', 'wan', 'xia', 'yua', 'zui',
        'ana', 'bar', 'car', 'din', 'ear', 'fra', 'gro', 'hin', 'ira', 'jwa', 'kre', 'lar'
    ]

    # 64 fricative sounds in alphabetical order
    fricatives = [
        'ba', 'ca', 'da', 'fa', 'ga', 'ha', 'ja', 'ka', 'la', 'mm', 'na', 'pa', 'ra', 'sa', 'th',
        'be', 'ce', 'de', 'fe', 'ge', 'he', 'll', 'ke', 'le', 'me', 'ne', 'pw', 'rr', 'sr',
        'bi', 'ch', 'di', 'ss', 'gi', 'ff', 'nn', 'ki', 'pp', 'mi', 'ni', 'pi', 'ri', 'sh',
        'bo', 'cl', 'do', 'fl', 'gl', 'dd', 'jo', 'ko', 'lo', 'mo', 'no', 'pl',
        'bb', 'cr', 'dr', 'fr', 'gr', 'kr', 'cc', 'pr', 'by'
    ]

    # 64 wah/vowel sounds in alphabetical order
    wahs = [
        'ah', 'ai', 'al', 'am', 'an', 'ar', 'as', 'at', 'aw', 'ay',
        'ea', 'ed', 'ee', 'eh', 'el', 'em', 'en', 'er', 'es', 'et',
        'ew', 'ey', 'ic', 'id', 'if', 'iu', 'il', 'im', 'in', 'ip',
        'ir', 'is', 'it', 'iv', 'ix', 'iy', 'oa', 'od', 'oh', 'ok',
        'ol', 'om', 'on', 'op', 'or', 'os', 'ot', 'ow', 'ox', 'oy',
        'ua', 'ub', 'ue', 'uh', 'ui', 'ul', 'um', 'un', 'up', 'ur',
        'us', 'ut', 'uw', 'uy'
    ]

    name = ""
    num_bits = 0

    # First character gets name start, then alternating fricatives/wah sounds
    for i, digit in enumerate(digits):
        char_index = digit

        num_bits += 1
        if num_bits >= 4:
            name += "-"
            num_bits = 0

        if i == 0:  # First character - name start
            name += name_starts[char_index]
        elif i % 2 == 1:  # Odd positions after first - fricatives
            name += fricatives[char_index]
        else:  # Even positions after first - wah sounds
            name += wahs[char_index]

    return name


def generate_name_from_id(cluster_id):
    """
    Generate a cluster name from a cluster ID.

    Args:
        cluster_id: int - the cluster ID to convert to a name

    Returns:
        str: Generated cluster name using deterministic phonetic mapping
    """
    return generate_name(cluster_id)