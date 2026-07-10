# Perfect Teammate 27

Perfect Teammate 27 is a desktop roster-building application for **Out of the Park Baseball 27 Perfect Team**.

It imports an OOTP Perfect Team card list, scores players using configurable modifiers, and builds several types of 26-player rosters.

## Features

- Imports OOTP 27 Perfect Team card data
- Uses owned-card information from the imported card list
- Customizable player-rating modifiers
- Saved modifier profiles
- Variant-card support
- Regular roster builder
- Salary-cap roster builder
- Slot roster builder
- Two-way player handling
- Roster export tools
- Cached imports for faster startup

## Roster Builders

### Regular Roster

Builds the strongest available roster while following the selected roster structure, position limits, pitcher requirements, and user preferences.

### Cap Roster

Builds a roster under a selected card-value cap while maintaining required roster and position coverage.

### Slot Roster

Builds an OOTP slot-style roster using the selected card-value slots and roster requirements.

## Requirements

- Windows
- Python 3.11 or newer
- OOTP Baseball 27
- An exported OOTP Perfect Team card list

The application uses the following major Python packages:

- pandas
- openpyxl
- customtkinter
- Pillow
- PuLP

## Running From Source

Open PowerShell in the project folder:

```powershell
cd C:\Projects\PerfectTeammate27

