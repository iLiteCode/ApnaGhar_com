"""Fill the Nearby Connectivity cache for every live property and project, so customers do not wait for (or depend on)
the public OpenStreetMap servers.

    python manage.py nearby_warm                 # only what is missing or out of date
    python manage.py nearby_warm --categories metro,school --passes 1

The public servers are shared and rate limited, so lookups run one at a time and the command stops early when many in a
row fail. Run it again later to fetch what is still missing.

Safe to repeat and to interrupt. Writes only the nearby cache; property and project records are never modified.
Nothing is stored while Google Places is the provider (its terms do not allow it)."""
import time
from django.core.management.base import BaseCommand

from RealEstateApp_Api import nearby_places as nb
from RealEstateApp_Api.models import Project, Property


class Command(BaseCommand):
    help = 'Pre-fetch nearby places around every live property and project.'

    def add_arguments(self, parser):
        parser.add_argument('--categories', default='', help='comma separated category keys (default: all)')
        parser.add_argument('--passes', type=int, default=2, help='rounds over whatever is still missing')
        parser.add_argument('--pause', type=float, default=3.0, help='seconds to wait between lookups')
        parser.add_argument('--give-up-after', type=int, default=8, help='stop after this many failures in a row')

    def handle(self, *args, **options):
        if nb.google_usable():
            self.stdout.write('Google Places is the active provider; its results are not cached. Nothing to do.')
            return
        wanted = [c for c in options['categories'].split(',') if c in nb.CATEGORIES] or list(nb.CATEGORIES)
        cells = {}
        for model in (Property, Project):
            for record in model.objects.filter(deleted_at__isnull=True):
                loc = nb._record_coords(record)
                if loc:
                    cells.setdefault(nb._cell(loc[0], loc[1]), (loc[0], loc[1]))
                else:
                    self.stdout.write(f'no usable location: {model.__name__} {record._id}')
        todo = [(c, lat, lon) for lat, lon in cells.values() for c in wanted if not self._done(c, lat, lon)]
        self.stdout.write(f'{len(cells)} locations, {len(wanted)} categories, {len(todo)} lookups needed')

        def one(job):
            """-> True when the list was fetched and stored."""
            category, lat, lon = job
            cfg = nb.CATEGORIES[category]
            eff = nb._effective(cfg, nb.RADIUS_OPTIONS[-1])        # the widest filter also answers the narrower ones
            try:
                entry = nb._fetch_from_providers(category, cfg, lat, lon, eff)
                nb._cache_put(nb._ckey(category, lat, lon, eff), entry, nb.CACHE_TTL_S if entry['places'] else nb.EMPTY_TTL_S)
                self.stdout.write(f'  ok   {category:<17} {lat:.3f},{lon:.3f} {len(entry["places"])} places')
                return True
            except nb.ProviderError:
                self.stdout.write(f'  fail {category:<17} {lat:.3f},{lon:.3f}')
                return False
            finally:
                time.sleep(options['pause'])

        for attempt in range(max(1, options['passes'])):
            if not todo:
                break
            if attempt:
                time.sleep(60)
                self.stdout.write(f'pass {attempt + 1}: {len(todo)} left')
            failed, in_a_row = [], 0
            for index, job in enumerate(todo):
                if one(job):
                    in_a_row = 0
                    continue
                failed.append(job)
                in_a_row += 1
                if in_a_row >= options['give_up_after']:
                    self.stdout.write('The providers are not answering; stopping here. Run this again later.')
                    self.stdout.write(f'finished; {len(failed) + len(todo) - index - 1} lookups still missing')
                    return
            todo = failed
        self.stdout.write(f'finished; {len(todo)} lookups still missing')

    @staticmethod
    def _done(category, lat, lon):
        cfg = nb.CATEGORIES[category]
        eff = nb._effective(cfg, nb.RADIUS_OPTIONS[-1])
        entry, _ = nb._from_cache(category, cfg, lat, lon, eff)
        return bool(entry) and nb._is_fresh(entry) and not entry.get('truncated')
