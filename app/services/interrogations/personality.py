from __future__ import annotations

import re

from app.services.cases.scenario_schema import CharacterSpec


_FEMININE_NAMES = {
    "anna", "ewa", "nina", "maria", "zofia", "katarzyna", "aleksandra", "joanna",
    "alicja", "elzbieta", "maja", "iga", "agnieszka", "irena", "wanda", "helena",
}
_MASCULINE_A_NAMES = {"kuba", "barnaba", "bonawentura", "kosma", "sawa", "jarema"}


def resolve_gender(character: CharacterSpec) -> str:
    """Use the explicit profile first, with a conservative Polish name fallback."""
    if character.gender != "unspecified":
        return character.gender
    first_name = re.split(r"\s+", character.full_name.strip(), maxsplit=1)[0].casefold()
    if first_name in _FEMININE_NAMES:
        return "female"
    if first_name in _MASCULINE_A_NAMES:
        return "male"
    if first_name.endswith("a"):
        return "female"
    if first_name:
        return "male"
    return "unspecified"


def grammar_guidance(gender: str) -> str:
    if gender == "female":
        return (
            "Mów o sobie konsekwentnie w rodzaju żeńskim: «byłam», «widziałam», "
            "«chciałam», «zdenerwowałam się». Nie używaj wobec siebie form męskich."
        )
    if gender == "male":
        return (
            "Mów o sobie konsekwentnie w rodzaju męskim: «byłem», «widziałem», "
            "«chciałem», «zdenerwowałem się». Nie używaj wobec siebie form żeńskich."
        )
    if gender == "nonbinary":
        return (
            "Nie przypisuj sobie rodzaju żeńskiego ani męskiego. Gdy polska forma "
            "przeszła wymusza rodzaj, przebuduj zdanie naturalnie, np. «nie pamiętam», "
            "«udało mi się», «to było dla mnie trudne»."
        )
    return "Nie zakładaj rodzaju rozmówcy ani nie używaj sprzecznych form gramatycznych."


def profile_for_prompt(character: CharacterSpec) -> dict[str, object]:
    gender = resolve_gender(character)
    address = {
        "pan_pani": "Zwracaj się do detektywa per pan/pani; nie używaj imienia bez powodu.",
        "first_name": "Zwracaj się do detektywa po imieniu, jeśli zostało podane.",
        "ty": "Zwracaj się do detektywa na ty.",
    }[character.address_style]
    register = {
        "formal": "Używaj formalnego języka.",
        "neutral": "Używaj naturalnego, neutralnego języka.",
        "informal": "Używaj swobodnego, potocznego języka bez przesadnej stylizacji.",
    }[character.formality]
    return {
        "name": character.full_name,
        "gender": gender,
        "age": character.age,
        "occupation": character.occupation,
        "biography": character.biography,
        "temperament_and_traits": character.personality,
        "speech_style": character.speech_style,
        "motivations": character.motivations,
        "private_secrets": character.secrets,
        "relationships": character.relationships,
        "attitude": character.attitude,
        "grammar_guidance": grammar_guidance(gender),
        "formality_guidance": register,
        "address_guidance": address,
    }
