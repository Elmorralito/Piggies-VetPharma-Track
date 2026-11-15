"""Display-name helpers reject Cognito federation subjects."""

from piggies_vetpharma_track.domain.identity.display_name import (
    display_name_from_email,
    is_usable_display_name,
)
from piggies_vetpharma_track.infrastructure.auth.cognito_jwt import _profile_name


def test_rejects_google_federation_username() -> None:
    assert not is_usable_display_name("Google_118375362920434164871")
    assert is_usable_display_name("Daniel Restrepo")
    assert display_name_from_email("drestrepohinc@gmail.com") == "drestrepohinc"


def test_cognito_profile_name_skips_google_subject() -> None:
    assert (
        _profile_name(
            {
                "name": "Google_118375362920434164871",
                "cognito:username": "Google_118375362920434164871",
                "given_name": "Daniel",
                "family_name": "Restrepo",
            }
        )
        == "Daniel Restrepo"
    )
    assert _profile_name({"cognito:username": "Google_118375362920434164871"}) is None
