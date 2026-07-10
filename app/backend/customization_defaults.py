# customization_defaults.py
#
# Holds the Default profile used by the app when:
# - the user first opens the app
# - a profile is missing
# - scoring is run with "Default"
#
# This dictionary matches EXACTLY the structure expected by customization.py
# and matches your UI spinbox sections.
#
# Phase I.E:
# All modifier defaults reset to 1.00.
# No positional/stat weighting should exist in the Default profile.

DEFAULT_PROFILE = {

    "Batting": {
        "Contact": {
            "1B": 1.00, "2B": 1.00, "3B": 1.00, "SS": 1.00,
            "LF": 1.00, "CF": 1.00, "RF": 1.00, "C": 1.00, "DH": 1.00
        },
        "Gap": {
            "1B": 1.00, "2B": 1.00, "3B": 1.00, "SS": 1.00,
            "LF": 1.00, "CF": 1.00, "RF": 1.00, "C": 1.00, "DH": 1.00
        },
        "Power": {
            "1B": 1.00, "2B": 1.00, "3B": 1.00, "SS": 1.00,
            "LF": 1.00, "CF": 1.00, "RF": 1.00, "C": 1.00, "DH": 1.00
        },
        "Eye": {
            "1B": 1.00, "2B": 1.00, "3B": 1.00, "SS": 1.00,
            "LF": 1.00, "CF": 1.00, "RF": 1.00, "C": 1.00, "DH": 1.00
        },
        "Avoid Ks": {
            "1B": 1.00, "2B": 1.00, "3B": 1.00, "SS": 1.00,
            "LF": 1.00, "CF": 1.00, "RF": 1.00, "C": 1.00, "DH": 1.00
        },
        "BABIP": {
            "1B": 1.00, "2B": 1.00, "3B": 1.00, "SS": 1.00,
            "LF": 1.00, "CF": 1.00, "RF": 1.00, "C": 1.00, "DH": 1.00
        },
    },

    "Defense - Infield": {
        "Infield Range": {
            "1B": 1.00, "2B": 1.00, "3B": 1.00, "SS": 1.00
        },
        "Infield Error": {
            "1B": 1.00, "2B": 1.00, "3B": 1.00, "SS": 1.00
        },
        "Infield Arm": {
            "1B": 1.00, "2B": 1.00, "3B": 1.00, "SS": 1.00
        },
        "DP": {
            "1B": 1.00, "2B": 1.00, "3B": 1.00, "SS": 1.00
        },
        "Pos Rating 1B": {
            "1B": 1.00, "2B": 1.00, "3B": 1.00, "SS": 1.00
        },
        "Pos Rating 2B": {
            "1B": 1.00, "2B": 1.00, "3B": 1.00, "SS": 1.00
        },
        "Pos Rating 3B": {
            "1B": 1.00, "2B": 1.00, "3B": 1.00, "SS": 1.00
        },
        "Pos Rating SS": {
            "1B": 1.00, "2B": 1.00, "3B": 1.00, "SS": 1.00
        },
    },

    "Defense - Outfield": {
        "OF Range": {
            "LF": 1.00, "CF": 1.00, "RF": 1.00
        },
        "OF Error": {
            "LF": 1.00, "CF": 1.00, "RF": 1.00
        },
        "OF Arm": {
            "LF": 1.00, "CF": 1.00, "RF": 1.00
        },
        "Pos Rating LF": {
            "LF": 1.00, "CF": 1.00, "RF": 1.00
        },
        "Pos Rating CF": {
            "LF": 1.00, "CF": 1.00, "RF": 1.00
        },
        "Pos Rating RF": {
            "LF": 1.00, "CF": 1.00, "RF": 1.00
        }
    },

    "Defense - Catcher": {
        "CatcherAbil": {
            "C": 1.00
        },
        "CatcherFrame": {
            "C": 1.00
        },
        "Catcher Arm": {
            "C": 1.00
        },
        "Pos Rating C": {
            "C": 1.00
        }
    },

    "Speed": {
        "Speed": {
            "C": 1.00, "1B": 1.00, "2B": 1.00, "3B": 1.00, "SS": 1.00,
            "LF": 1.00, "CF": 1.00, "RF": 1.00, "DH": 1.00
        },
        "Steal Rate": {
            "C": 1.00, "1B": 1.00, "2B": 1.00, "3B": 1.00, "SS": 1.00,
            "LF": 1.00, "CF": 1.00, "RF": 1.00, "DH": 1.00
        },
        "Stealing": {
            "C": 1.00, "1B": 1.00, "2B": 1.00, "3B": 1.00, "SS": 1.00,
            "LF": 1.00, "CF": 1.00, "RF": 1.00, "DH": 1.00
        },
        "Baserunning": {
            "C": 1.00, "1B": 1.00, "2B": 1.00, "3B": 1.00, "SS": 1.00,
            "LF": 1.00, "CF": 1.00, "RF": 1.00, "DH": 1.00
        },
    },

    "Pitching": {
        "Stuff": {
            "SP": 1.00, "RP": 1.00, "CL": 1.00
        },
        "Movement": {
            "SP": 1.00, "RP": 1.00, "CL": 1.00
        },
        "Control": {
            "SP": 1.00, "RP": 1.00, "CL": 1.00
        },
        "pHR": {
            "SP": 1.00, "RP": 1.00, "CL": 1.00
        },
        "pBABIP": {
            "SP": 1.00, "RP": 1.00, "CL": 1.00
        },
        "Stamina": {
            "SP": 1.00, "RP": 1.00, "CL": 1.00
        },
        "Hold": {
            "SP": 1.00, "RP": 1.00, "CL": 1.00
        },
        "Velocity Value": {
            "SP": 1.00, "RP": 1.00, "CL": 1.00
        },
        "Arsenal Score": {
            "SP": 1.00, "RP": 1.00, "CL": 1.00
        },
    }
}