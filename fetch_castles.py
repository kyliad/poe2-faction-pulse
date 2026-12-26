def normalize_flags(raw_castle: dict) -> tuple[bool, bool, bool, list[str]]:
    blood_moon = False
    under_attack = False
    destroyed = False
    extra_flags: list[str] = []

    raw_flags = pick(raw_castle, "flags", "status_flags", "statusFlags", "state", default=None)
    if isinstance(raw_flags, list):
        for f in raw_flags:
            fs = str(f).strip()
            fl = fs.lower().replace("_", " ").replace("-", " ")
            if "destroy" in fl or "ruin" in fl or "nuked" in fl:
                destroyed = True
            elif "blood" in fl and "moon" in fl:
                blood_moon = True
            elif "attack" in fl or "siege" in fl:
                under_attack = True
            elif fs:
                extra_flags.append(fs)
    elif isinstance(raw_flags, dict):
        for k, v in raw_flags.items():
            if not v:
                continue
            kl = str(k).lower().replace("_", " ").replace("-", " ")
            if "destroy" in kl or "ruin" in kl or "nuked" in kl:
                destroyed = True
            elif "blood" in kl and "moon" in kl:
                blood_moon = True
            elif "attack" in kl or "siege" in kl:
                under_attack = True
            else:
                extra_flags.append(str(k))
    elif isinstance(raw_flags, str) and raw_flags.strip():
        fl = raw_flags.lower()
        if "destroy" in fl:
            destroyed = True
        if "blood" in fl:
            blood_moon = True
        if "attack" in fl or "siege" in fl:
            under_attack = True

    if bool(pick(raw_castle, "destroyed", "is_destroyed", "isDestroyed", default=False)):
        destroyed = True
    if bool(pick(raw_castle, "blood_moon", "bloodMoon", "is_blood_moon", "isBloodMoon", default=False)):
        blood_moon = True
    if bool(pick(raw_castle, "under_attack", "underAttack", "is_under_attack", "isUnderAttack", "currently_under_attack", default=False)):
        under_attack = True

    return blood_moon, under_attack, destroyed, extra_flags
