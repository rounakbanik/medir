"""Tests for the salt-suffix fallback in the Drugs@FDA ingredient join.

DrugBank records a base drug name ("Abacavir"); Drugs@FDA records the marketed
salt ("ABACAVIR SULFATE"). The exact lookup missed every such pair, which made
the drug ineligible and removed it from every ranking. These tests pin the
fallback and, just as importantly, pin what it must refuse to do.
"""

import pytest

from drug_repurpose_ir.team import SALT_TOKENS, salt_normalized_index, strip_salt


def test_strips_a_single_salt_suffix():
    assert strip_salt("abacavir sulfate") == "abacavir"
    assert strip_salt("amlodipine besylate") == "amlodipine"
    assert strip_salt("donepezil hydrochloride") == "donepezil"


def test_strips_stacked_salt_and_hydrate_tokens():
    assert strip_salt("morphine sulfate anhydrous") == "morphine"
    assert strip_salt("memantine hydrochloride monohydrate") == "memantine"


def test_returns_empty_when_there_is_no_salt_suffix():
    # "" means "no salt-normalised form exists", so the caller falls through
    # to manual review rather than inventing a match.
    assert strip_salt("zidovudine") == ""
    assert strip_salt("donepezil") == ""


def test_never_strips_to_nothing_or_to_a_stub():
    assert strip_salt("sodium") == ""
    # Below the four-character floor the paper matcher already uses.
    assert strip_salt("tin chloride") == ""
    assert strip_salt("iron sulfate") == "iron"  # exactly at the floor, so kept


def test_prodrug_suffixes_are_not_salt_tokens():
    # Tenofovir disoproxil and tenofovir alafenamide are distinct compounds
    # with distinct DrugBank IDs. Collapsing them would be a worse error than
    # the one this fallback fixes.
    assert "disoproxil" not in SALT_TOKENS
    assert "alafenamide" not in SALT_TOKENS
    assert strip_salt("tenofovir disoproxil") == ""
    assert strip_salt("tenofovir alafenamide") == ""


def test_index_maps_base_name_to_the_salt_record():
    ingredients = {"abacavir sulfate": [("ABACAVIR SULFATE", "N020977", "1998-12-17")]}
    index = salt_normalized_index(ingredients)
    assert index["abacavir"] == [("ABACAVIR SULFATE", "N020977", "1998-12-17")]


def test_index_skips_a_base_the_fda_file_already_lists_exactly():
    ingredients = {
        "donepezil": [("DONEPEZIL", "N020690", "1996-11-25")],
        "donepezil hydrochloride": [("DONEPEZIL HYDROCHLORIDE", "N021720", "2004-01-01")],
    }
    assert "donepezil" not in salt_normalized_index(ingredients)


def test_index_collects_several_salts_of_one_base():
    ingredients = {
        "metoprolol tartrate": [("METOPROLOL TARTRATE", "N017963", "1978-08-10")],
        "metoprolol succinate": [("METOPROLOL SUCCINATE", "N019962", "1992-01-10")],
    }
    assert len(salt_normalized_index(ingredients)["metoprolol"]) == 2


def test_names_without_salts_produce_no_index_entries():
    assert salt_normalized_index({"zidovudine": [("ZIDOVUDINE", "N019655", "1987-03-19")]}) == {}


@pytest.mark.parametrize(
    "name,expected",
    [
        ("abacavir sulfate", "abacavir"),
        ("efavirenz", ""),
        ("lamivudine", ""),
        ("stavudine", ""),
    ],
)
def test_antiretroviral_cases_from_the_anchor_study(name, expected):
    assert strip_salt(name) == expected
