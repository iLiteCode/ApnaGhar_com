"""
Idempotent seed for the category-wise amenities catalog.

    python manage.py seed_amenities [--dry-run]

* Existing amenities (matched by normalised name or alias) keep their _id, their name and their image. Only MISSING
  metadata (category / applicable_to / display_order / is_active) is filled in, and the image is replaced only when the
  stored file does not exist on disk (e.g. "Commercial Space").
* Missing amenities are created with an original icon from RealEstateApp_Api/amenity_assets/<category>/.
* Icons are copied to MEDIA_ROOT/amenities/<category>/ (persistent bind mount in Docker).
* Nothing is deleted, nothing is assigned to existing properties / projects. Running it again changes nothing.
"""
import os

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand

from RealEstateApp_Api.amenity_catalog import CATEGORIES, norm_name
from RealEstateApp_Api.models import Amenity

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'amenity_assets')

# category slug -> [(name, [aliases], icon file slug or None, applicable_to)]
# Names of amenities that already exist in the database are listed with their exact current name.
CATALOG = {
    'basic': [
        ('Car Parking', [], 'car-parking', 'both'),
        ('Visitors Parking Area', ['Visitor Parking'], None, 'both'),
        ('Lift', ['Elevator'], 'lift', 'both'),
        ('Power Backup', [], None, 'both'),
        ('24x7 Water Supply', ['Water Supply'], 'water-supply', 'both'),
        ('Gas Pipeline', [], None, 'both'),
        ('Intercom Facility', ['Intercom'], 'intercom', 'both'),
        ('Maintenance Staff', [], 'maintenance-staff', 'both'),
    ],
    'security': [
        ('Security Guard', [], None, 'both'),
        ('CCTV Surveillance', ['CCTV', 'CCTV Camera'], 'cctv-surveillance', 'both'),
        ('Fire Fighting System', ['Fire Safety'], 'fire-fighting', 'both'),
        ('Video Door Phone', [], 'video-door-phone', 'both'),
        ('Gated Community', [], 'gated-community', 'both'),
        ('Smoke Detectors', [], 'smoke-detector', 'both'),
    ],
    'sports': [
        ('Gymnasium', ['Gym'], None, 'both'),
        ('Swimming Pool', [], None, 'both'),
        ('Badminton Court', [], 'badminton-court', 'both'),
        ('Tennis Court', [], 'tennis-court', 'both'),
        ('Basketball Court', [], 'basketball-court', 'both'),
        ('Cricket Net Practice', [], 'cricket-net-practice', 'both'),
        ('Jogging Track', [], 'jogging-track', 'both'),
        ('Yoga & Meditation Area', [], 'yoga-meditation-area', 'both'),
        ('Indoor Games Room', [], 'indoor-games-room', 'both'),
    ],
    'lifestyle': [
        ('Club house', ['Clubhouse', 'Club House'], None, 'both'),
        ("Children's Play Area", ["Chidren's Play Area", 'Childrens Play Area', 'Kids Play Area'], None, 'both'),
        ('Park', [], None, 'both'),
        ('Amphitheatre', [], 'amphitheatre', 'both'),
        ('Mini Theatre', [], 'mini-theatre', 'both'),
        ('Party Hall', [], 'party-hall', 'both'),
        ('Library & Reading Room', [], 'library-reading-room', 'both'),
        ('Senior Citizen Zone', [], 'senior-citizen-zone', 'both'),
        ('Pet Park', [], 'pet-park', 'both'),
    ],
    'eco-friendly': [
        ('Solar Panels', [], 'solar-panels', 'both'),
        ('Rainwater Harvesting', [], 'rainwater-harvesting', 'both'),
        ('Sewage Treatment Plant', [], 'sewage-treatment-plant', 'both'),
        ('EV Charging Station', [], 'ev-charging-station', 'both'),
        ('Smart Home Automation', [], 'smart-home-automation', 'both'),
        ('Waste Segregation', [], 'waste-segregation', 'both'),
    ],
    'commercial': [
        ('Commercial Space', [], 'commercial-space', 'both'),
        ('Convenience Store', [], 'convenience-store', 'both'),
        ('ATM', [], 'atm', 'both'),
        ('Co-working Space', [], 'co-working-space', 'both'),
        ('Conference Room', [], 'conference-room', 'both'),
        ('Food Court', [], 'food-court', 'both'),
        ('Medical Store', [], 'medical-store', 'both'),
    ],
    'premium': [
        ('Concierge Service', [], 'concierge-service', 'both'),
        ('Rooftop Lounge', [], 'rooftop-lounge', 'both'),
        ('Spa & Sauna', [], 'spa-sauna', 'both'),
        ('Infinity Pool', [], 'infinity-pool', 'both'),
        ('Valet Parking', [], 'valet-parking', 'both'),
        ('Private Theatre', [], 'private-theatre', 'both'),
    ],
}


class Command(BaseCommand):
    help = 'Seed / complete the category-wise amenities catalog (idempotent).'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Report what would change, write nothing.')

    def _install_icon(self, cat, slug, dry):
        """Copy the packaged icon into MEDIA_ROOT/amenities/<cat>/<slug>.svg; returns the relative path stored in the DB."""
        rel = f'amenities/{cat}/{slug}.svg'
        src = os.path.join(ASSETS, cat, f'{slug}.svg')
        if not os.path.isfile(src):
            return None
        if not dry:
            with open(src, 'rb') as f:
                data = f.read()
            if default_storage.exists(rel):
                default_storage.delete(rel)        # our own packaged file: keep it identical to the source
            default_storage.save(rel, ContentFile(data))
        return rel

    def handle(self, *args, **opts):
        dry = opts['dry_run']
        existing = {}
        for a in Amenity.objects.all():
            existing.setdefault(norm_name(a.amenity_name), a)
        stats = {'created': 0, 'metadata': 0, 'image_fixed': 0, 'unchanged': 0, 'no_icon': 0}
        for _, (slug, label) in enumerate(CATEGORIES):
            for n, (name, aliases, icon_slug, applicable) in enumerate(CATALOG[slug], start=1):
                order = n * 10
                a = next((existing[k] for k in (norm_name(name), *map(norm_name, aliases)) if k in existing), None)
                if a is None:
                    rel = self._install_icon(slug, icon_slug, dry) if icon_slug else None
                    if not rel:
                        stats['no_icon'] += 1
                        self.stderr.write(f'  ! no icon available for new amenity {name!r}: skipped')
                        continue
                    if not dry:
                        a = Amenity.objects.create(user_id='ADMIN123', amenity_name=name, amenity_icon=rel, category=slug,
                                                   applicable_to=applicable, display_order=order, is_active=True)
                        existing[norm_name(name)] = a
                    stats['created'] += 1
                    self.stdout.write(f'  + created  [{slug}] {name}')
                    continue
                changed = False
                if not a.category:
                    a.category, changed = slug, True
                if not a.applicable_to:
                    a.applicable_to, changed = applicable, True
                if not a.display_order:
                    a.display_order, changed = order, True
                if a.is_active is None:
                    a.is_active, changed = True, True
                icon = str(a.amenity_icon or '').lstrip('/')
                if not icon or not default_storage.exists(icon):
                    rel = self._install_icon(slug, icon_slug, dry) if icon_slug else None
                    if rel:
                        self.stdout.write(f'  ~ image missing on disk for {a.amenity_name!r} ({icon or "none"}): replaced by {rel}')
                        a.amenity_icon, changed = rel, True
                        stats['image_fixed'] += 1
                    else:
                        self.stderr.write(f'  ! image missing for {a.amenity_name!r} and no packaged icon exists')
                if changed:
                    if not dry:
                        a.save()
                    stats['metadata'] += 1
                    self.stdout.write(f'  ~ updated  [{slug}] {a.amenity_name}')
                else:
                    stats['unchanged'] += 1
        self.stdout.write(self.style.SUCCESS(f"{'DRY RUN - ' if dry else ''}done: {stats}"))
