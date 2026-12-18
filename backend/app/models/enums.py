from enum import Enum


class MumbaiZone(str, Enum):
    SOUTH_MUMBAI = "South Mumbai"
    CENTRAL_MUMBAI = "Central Mumbai"
    WESTERN_SUBURBS = "Western Suburbs"
    EASTERN_SUBURBS = "Eastern Suburbs"
    THANE = "Thane"
    NAVI_MUMBAI = "Navi Mumbai"


class OwnershipType(str, Enum):
    GOVERNMENT = "GOVERNMENT"
    PRIVATE = "PRIVATE"


class EDStatus(str, Enum):
    OPEN = "OPEN"
    LIMITED = "LIMITED"
    CLOSED = "CLOSED"


class DataSource(str, Enum):
    LIVE = "LIVE"
    MANUAL = "MANUAL"
    SIMULATED = "SIMULATED"


class DataFreshness(str, Enum):
    FRESH = "FRESH"
    AGING = "AGING"
    STALE = "STALE"


class ConfirmationStatus(str, Enum):
    CONFIRMED = "CONFIRMED"
    UNCONFIRMED = "UNCONFIRMED"
    DIVERTING = "DIVERTING"
