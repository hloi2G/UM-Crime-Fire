"""Step 2: offense group, plain-language label, setting and outcome for each incident.

Edit GROUPS / LABEL to change how DPSS descriptions are grouped and named.
A description DPSS starts using that is not listed in GROUPS is placed in
"Other incidents", flagged on the page, and reported as a warning in the
GitHub Actions log, so the daily update never stops because of it.
"""
import re
import pandas as pd

GROUPS = {
    'Crimes against persons': ['ASSAULT OR BATTERY', 'ASSAULT OR BATTERY - IP', 'DOMESTIC ASSAULT', 'DOMESTIC ASSAULT - IP',
        'CRIMINAL SEXUAL CONDUCT', 'SEX OFFENSE OTHER - IND EXPOSE', 'STALKING', 'HARASSMENT', 'FAMILY ABUSE OR NEGLECT',
        'CRIMINAL SEXUAL CONDUCT/BURGLARY B&E', 'DOMESTIC ASSAULT/MDOP'],
    'Crimes against property': ['LARCENY', 'LARCENY - IP', 'RETAIL FRAUD ALL DEGREES', 'BURGLARY OF ALL TYPES - RESIDENT',
        'BURGLARY OF ALL TYPES - NON RESIDN', 'BURGLARY OF ALL TYPES - IP', 'UNLAWFUL DRIVING AWAY', 'PROPERTY DAMAGE - MDOP',
        'FRAUDULENT ACTIVITY', 'EXTORTION', 'STOLEN OR RECOVERED PROPERTY', 'CRIME INVOLVING ELECTRONIC DEVICE',
        'ROBBERY ALL TYPES'],
    'Drug and alcohol': ['DRUG VIOLATION - VCSA', 'MINOR IN POSSESSION', 'ORDINANCE VIOLATION - ALCOHOL'],
    'Traffic': ['CRASH - FAIL TO RP', 'CRASH - HIT/RUN', 'OPERATING WHILE INTOXICATED', 'TRAFFIC STOP'],
    'Public order': ['TRESPASS', 'DISORDERLY CONDUCT', 'WEAPONS OFFENSE', 'OBSTRUCTING POLICE', 'OBSTRUCTING JUSTICE',
        'ORDINANCE VIOLATION - BIKE', 'ORDINANCE VIOLATION - OTHER', 'ORDINANCE VIOLATION - SKATEBRD', 'ORDINANCE VIOLATION - SALES',
        'ORDINANCE VIOLATION - FAIL ID', 'ORDINANCE VIOLATION - DISORDERLY', 'INCIDENT INVOLVING THREAT OR DEVICE'],
    'Fire': ['FIRE'],
    'Other incidents': ['FAMILY/ACQUAINT DISPUTE', 'HATE OR BIAS INCIDENT', 'SUSPICIOUS INCIDENT OR PERSON',
        'ASSIST OUTSIDE LE AGENCY', 'CRIMES NOT CATEGORIZED'],
}
GROUP_ORDER = ['Crimes against property', 'Drug and alcohol', 'Public order', 'Crimes against persons',
               'Traffic', 'Fire', 'Other incidents']
FALLBACK_GROUP = 'Other incidents'

LABEL = {'DRUG VIOLATION - VCSA': 'Drug violation', 'CRASH - FAIL TO RP': 'Crash, failure to report',
    'PROPERTY DAMAGE - MDOP': 'Property damage', 'SEX OFFENSE OTHER - IND EXPOSE': 'Indecent exposure',
    'ORDINANCE VIOLATION - BIKE': 'Ordinance violation: bicycle', 'ORDINANCE VIOLATION - SKATEBRD': 'Ordinance violation: skateboard',
    'ORDINANCE VIOLATION - ALCOHOL': 'Ordinance violation: alcohol', 'ORDINANCE VIOLATION - SALES': 'Ordinance violation: sales',
    'ORDINANCE VIOLATION - FAIL ID': 'Ordinance violation: failure to identify',
    'ORDINANCE VIOLATION - DISORDERLY': 'Ordinance violation: disorderly', 'ORDINANCE VIOLATION - OTHER': 'Ordinance violation: other',
    'CRASH - HIT/RUN': 'Crash, hit and run', 'FAMILY/ACQUAINT DISPUTE': 'Family or acquaintance dispute',
    'BURGLARY OF ALL TYPES - RESIDENT': 'Burglary, residential', 'BURGLARY OF ALL TYPES - NON RESIDN': 'Burglary, non-residential',
    'BURGLARY OF ALL TYPES - IP': 'Burglary, in progress', 'LARCENY - IP': 'Larceny, in progress',
    'ASSAULT OR BATTERY - IP': 'Assault or battery, in progress', 'DOMESTIC ASSAULT - IP': 'Domestic assault, in progress',
    'RETAIL FRAUD ALL DEGREES': 'Retail fraud', 'UNLAWFUL DRIVING AWAY': 'Unlawful driving away (vehicle)',
    'ASSIST OUTSIDE LE AGENCY': 'Assist outside agency', 'INCIDENT INVOLVING THREAT OR DEVICE': 'Threat or device',
    'CRIME INVOLVING ELECTRONIC DEVICE': 'Crime involving electronic device',
    'SUSPICIOUS INCIDENT OR PERSON': 'Suspicious incident or person', 'ROBBERY ALL TYPES': 'Robbery',
    'CRIMINAL SEXUAL CONDUCT/BURGLARY B&E': 'Criminal sexual conduct and burglary',
    'DOMESTIC ASSAULT/MDOP': 'Domestic assault and property damage'}

SETTINGS = ['Building or grounds', 'Parking or parked vehicle', 'Roadway', 'Open space']
OUTCOMES = ['Report or assistance', 'Unfounded', 'Arrest', 'Unable to locate', 'Referred', 'Trespass warning',
            'Verbal warning', 'Ejected', 'Cancelled / no report', 'Citation']


def outcome(s):
    if re.search(r'ARREST', s): return 'Arrest'
    if re.search(r'CITATION', s): return 'Citation'
    if re.search(r'TRESPASS', s): return 'Trespass warning'
    if re.search(r'EJECTED', s): return 'Ejected'
    if re.search(r'VERBAL WARNING', s): return 'Verbal warning'
    if re.search(r'DISCIPLINARY|TOT |AAPD|MIP', s): return 'Referred'
    if re.search(r'UNFOUNDED|FALSE ALARM', s): return 'Unfounded'
    if re.search(r'CANCEL|NO REPORT|DID NOT WANT', s): return 'Cancelled / no report'
    if re.search(r'UTL|GOA', s): return 'Unable to locate'
    return 'Report or assistance'


def classify(df):
    xw = {d: g for g, ds in GROUPS.items() for d in ds}
    unknown = sorted(set(df.description) - set(xw))
    df['group'] = df.description.map(xw).fillna(FALLBACK_GROUP)
    df['offense'] = df.description.map(lambda d: LABEL.get(d, d.capitalize() if d else 'No description'))

    # ---- Setting ----
    loc = df.location.str.upper(); addr = df.address.str.upper(); nar = df.narrative.str.lower()
    is_parking_loc = loc.str.contains(r'PARKING|^LOT |^LOT$|\bSTRUCT\b|POOL LOT') | addr.str.match(r'^LOT ')
    vehicle_nar = nar.str.contains(r"hit (?:their|a|another|two|his|her|the|my|someone's|an unoccupied) (?:other )?vehicle|from (?:their|his|her|a|the|several|multiple) vehicles?|vehicles? (?:was|were) broken into|broke into (?:their|a|the) vehicle|catalytic|damage to (?:their|a|the) vehicle|their vehicle (?:was|had been) (?:damaged|stolen|keyed)|vehicle stolen|stolen vehicle|part of their vehicle|could not find their vehicle")
    intersection = addr.str.contains(r'/') | loc.str.contains(r'/')
    block = addr.str.contains(r'\bBLOCK\b|\bBLK\b')
    traffic_stop = nar.str.contains('traffic stop') | df.description.isin(['TRAFFIC STOP'])
    OPEN = r'^DIAG$|NICHOLS ARBORETUM$|PEDESTRIAN BRIDGE|REGENTS PLAZA|^CCTC$|CENTRAL CAMPUS (?:TRANSIT|AREA)'
    open_loc = loc.str.contains(OPEN) | addr.str.contains(r'^CCTC$|CENTRAL CAMPUS (?:TRANSIT|AREA)') | nar.str.contains(r'\bon the diag\b')
    named = loc.ne('')
    setting = pd.Series('Building or grounds', index=df.index)
    setting[open_loc] = 'Open space'
    setting[intersection | (block & ~named)] = 'Roadway'
    setting[traffic_stop] = 'Roadway'
    setting[is_parking_loc | (vehicle_nar & ~traffic_stop & ~intersection)] = 'Parking or parked vehicle'
    setting[traffic_stop | (intersection & df.group.eq('Traffic'))] = 'Roadway'
    # Traffic events not already on a roadway: moving-vehicle events -> Roadway, the rest -> parked vehicle
    tr = df.group.eq('Traffic') & ~setting.eq('Roadway')
    moving = nar.str.contains(r"\bbus\b|while (?:they were )?driving|being hit by a vehicle|pedestrian|light pole")
    setting[tr & moving] = 'Roadway'
    setting[tr & ~moving] = 'Parking or parked vehicle'
    df['setting'] = setting

    # ---- Outcome (most significant disposition) ----
    df['outcome'] = df.disposition.str.upper().map(outcome)
    cust = nar.str.contains(r'taken into custody|arrested|was lodged')
    df.loc[cust & df.outcome.isin(['Report or assistance', 'Referred', 'Verbal warning', 'Ejected', 'Trespass warning']), 'outcome'] = 'Arrest'
    unf = nar.str.contains(r'no (?:larceny|crime|assault|crash[- ]fail to report|crash-fail to report|unlawful driving away[^.]*|trespass|property damage|fraud|fire) (?:occurred|was committed)|property was (?:located|found)[^.]*\. no larceny')
    df.loc[unf & ~df.outcome.isin(['Arrest', 'Citation']), 'outcome'] = 'Unfounded'
    return df, unknown
