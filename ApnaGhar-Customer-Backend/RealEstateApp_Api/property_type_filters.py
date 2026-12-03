"""Homepage "Property Type + BHK" filter -> database conditions (single source of truth).

The customer UI sends stable KEYS ("flat", "house_villa", "office_space" ...) and BHK keys ("1".."5", "5plus"); this module translates
them to the values that the existing Add Property form actually stores in the `property` collection. Translated labels in the UI never
reach the database, and nothing is matched on a display string.

How listings are stored (from the Add Property form, postproperty/AddNewProperty.js):
  building_type  Residential | Commercial
  property_type  Residential: Apartment, Plot/Land ("Plot" is saved as Plot/Land), Independent House/Villa, Independent/Builder Floor,
                 1RK/Studio Apartment, Service Apartment, Farmhouse, Other
                 Commercial: Office ("Office Space" is saved as Office), Retail, Plot/Land (the form's "Land"), Storage, Industry,
                 Hospitality, Other
  office_type    the commercial sub-type: Retail -> Commercial Shops / Commercial Showrooms; Land -> Commercial Land/Inst. Land,
                 Industrial Lands/Plots, Agricultural/Farm Land; Storage -> Ware House / Cold Storage; Industry -> Factory / Manufacturing
  bhk_type       1 BHK, 1.5 BHK, 2 BHK, 2.5 BHK, 3 BHK, 3.5 BHK, 4 BHK, 5 BHK, 6 BHK, 6+ BHK (also 1 RK / Studio)

Logic: types are OR-ed together; each type carries its own conditions (AND); BHK is applied ONLY to dwelling types, so
"(Flat AND 2 BHK) OR Office Space" never drops offices for having no BHK. Different groups (category, city, budget ...) are AND-ed by
the caller exactly as before.
"""
from django.db.models import Q

RES, COM = 'Residential', 'Commercial'

# key -> conditions on stored fields. A condition value that is a list means "any of".
TYPE_DEFS = {
    # Residential
    'flat': {'building_type': [RES], 'property_type': ['Apartment', 'Flat/Apartment', 'Independent/Builder Floor', 'Builder Floor',
                                                       'Service Apartment', '1RK/Studio Apartment'], 'bhk': True},
    'house_villa': {'building_type': [RES], 'property_type': ['Independent House/Villa'], 'bhk': True},
    'plot': {'building_type': [RES], 'property_type': ['Plot/Land', 'Plot'], 'bhk': False},
    'builder_floor': {'building_type': [RES], 'property_type': ['Independent/Builder Floor', 'Builder Floor'], 'bhk': True},
    # Land (homepage Plots / Land tab). 'land' is every land record, whatever sub-type it carries.
    'land': {'property_type': ['Plot/Land', 'Plot', 'Land'], 'bhk': False},
    'commercial_plot': {'building_type': [COM], 'property_type': ['Plot/Land', 'Land'], 'office_type': ['Commercial Land/Inst. Land'], 'bhk': False},
    'industrial_land': {'building_type': [COM], 'property_type': ['Plot/Land', 'Land'], 'office_type': ['Industrial Lands/Plots'], 'bhk': False},
    # Commercial
    'shop': {'building_type': [COM], 'property_type': ['Retail'], 'office_type': ['Commercial Shops'], 'bhk': False},
    'showroom': {'building_type': [COM], 'property_type': ['Retail'], 'office_type': ['Commercial Showrooms'], 'bhk': False},
    'industrial': {'building_type': [COM], 'property_type': ['Industry'], 'bhk': False},
    'hospitality': {'building_type': [COM], 'property_type': ['Hospitality'], 'bhk': False},
    'office_space': {'building_type': [COM], 'property_type': ['Office', 'Office Space'], 'bhk': False},
    'shop_showroom': {'building_type': [COM], 'property_type': ['Retail'], 'bhk': False},
    'commercial_land': {'building_type': [COM], 'property_type': ['Plot/Land', 'Land'],
                        'office_type': ['Commercial Land/Inst. Land', 'Industrial Lands/Plots'], 'bhk': False},
    'warehouse_godown': {'building_type': [COM], 'property_type': ['Storage', 'Warehouse'], 'bhk': False},
    # The Add Property form has one "Industry" type with two sub-types; there is no separate "shed" value stored today.
    'industrial_building': {'building_type': [COM], 'property_type': ['Industry'], 'office_type': ['Factory'], 'bhk': False},
    'industrial_shed': {'building_type': [COM], 'property_type': ['Industry'], 'office_type': ['Manufacturing'], 'bhk': False},
    # Other
    'agricultural_land': {'property_type': ['Plot/Land', 'Land'], 'office_type': ['Agricultural/Farm Land'], 'bhk': False},
    'farm_house': {'building_type': [RES], 'property_type': ['Farmhouse', 'Farm House'], 'bhk': False},   # no BHK data collected for farmhouses
}

# "N BHK" also covers "N.5 BHK" (N bedrooms + a study/extra room). 5+ means MORE than five bedrooms.
BHK_DEFS = {
    '1': ['1 BHK', '1.5 BHK'], '2': ['2 BHK', '2.5 BHK'], '3': ['3 BHK', '3.5 BHK'], '4': ['4 BHK', '4.5 BHK'], '5': ['5 BHK', '5.5 BHK'],
    '5plus': ['6 BHK', '6+ BHK'],
}

DWELLING_TYPES = [k for k, v in TYPE_DEFS.items() if v['bhk']]


class TypeFilterError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def _as_list(v):
    if v is None or v == '':
        return []
    if isinstance(v, (list, tuple)):
        return [str(x).strip() for x in v if str(x).strip()]
    return [s.strip() for s in str(v).split(',') if s.strip()]


def _type_q(key, bhk_values):
    d = TYPE_DEFS[key]
    q = Q(property_type__in=d['property_type'])
    if d.get('building_type'):
        q &= Q(building_type__in=d['building_type'])
    if d.get('office_type'):
        q &= Q(office_type__in=d['office_type'])
    if bhk_values and d['bhk']:
        q &= Q(bhk_type__in=bhk_values)
    return q


def build_q(types, bhk):
    """-> Q or None (None = no type / BHK restriction). Raises TypeFilterError for anything invalid (never ignored silently)."""
    types, bhk = _as_list(types), _as_list(bhk)
    bad = [t for t in types if t not in TYPE_DEFS]
    if bad:
        raise TypeFilterError('invalid_property_type', f'Unknown property type: {", ".join(bad[:3])}.')
    badb = [b for b in bhk if b not in BHK_DEFS]
    if badb:
        raise TypeFilterError('invalid_bhk', f'Unknown BHK value: {", ".join(badb[:3])}.')
    types = list(dict.fromkeys(types))
    bhk = list(dict.fromkeys(bhk))
    if not types and not bhk:
        return None
    if bhk and types and not any(TYPE_DEFS[t]['bhk'] for t in types):
        raise TypeFilterError('bhk_not_applicable', 'BHK applies only to Flat or House/Villa.')
    if not types:                          # BHK chosen on its own: it can only mean dwellings
        types = DWELLING_TYPES
    values = [v for b in bhk for v in BHK_DEFS[b]]
    q = None
    for t in types:
        tq = _type_q(t, values)
        q = tq if q is None else (q | tq)
    return q
