# coremovieshub/management/commands/seed_universes.py
"""
One-time seed of popular cinematic universes + auto-link to existing movies.

Usage:
    python manage.py seed_universes
    python manage.py seed_universes --reset
"""

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify

from coremovieshub.models import (
    CinematicUniverse,
    TelegramMovie,
    UniverseMembership,
)


UNIVERSES = [
    # ------------------------------------------------------
    # YRF SPY UNIVERSE
    # ------------------------------------------------------
    {
        "name": "YRF Spy Universe",
        "studio": "Yash Raj Films",
        "accent_color": "#e50914",
        "is_featured": True,
        "description": (
            "Produced by Yash Raj Films, this high-octane Hindi action "
            "franchise connects secret agents like Tiger (Salman Khan), "
            "Pathaan (Shah Rukh Khan), and Kabir (Hrithik Roshan)."
        ),
        "titles": [
            ("Ek Tha Tiger", 2012, "Tiger / Agent Avinash Singh Rathore", "Where it all begins."),
            ("Tiger Zinda Hai", 2017, "Tiger", "Tiger returns for a hostage rescue in Iraq."),
            ("War", 2019, "Kabir / Khalid", "Introduces Kabir and the YRF Spy Universe merge."),
            ("Pathaan", 2023, "Pathaan", "Shah Rukh Khan's entry; first crossover with Tiger."),
            ("Tiger 3", 2023, "Tiger", "Direct sequel to both Pathaan and Tiger Zinda Hai."),
            ("War 2", 2025, "Kabir / Agent Vikram", "Kabir and Pathaan cross paths."),
        ],
    },

    # ------------------------------------------------------
    # LOKESH CINEMATIC UNIVERSE (LCU)
    # ------------------------------------------------------
    {
        "name": "Lokesh Cinematic Universe (LCU)",
        "studio": "Dream Warrior Pictures / Seven Screen Studio",
        "accent_color": "#f59e0b",
        "is_featured": True,
        "description": (
            "Tamil director Lokesh Kanagaraj's shared universe of gritty "
            "action thrillers — Kaithi, Vikram, and Leo — where a lethal "
            "drug syndicate ties together a truck driver, a black-ops "
            "veteran, and a café owner with a violent past."
        ),
        "titles": [
            ("Kaithi", 2019, "Dilli", "The origin point. A released prisoner races to save poisoned cops."),
            ("Vikram", 2022, "Vikram / Karnan", "Kamal Haasan leads a black-ops mission against a drug cartel."),
            ("Leo", 2023, "Parthiban / Leo Das", "Vijay's entry — a café owner hiding a violent past."),
        ],
    },

    # ------------------------------------------------------
    # MARVEL CINEMATIC UNIVERSE
    # ------------------------------------------------------
    {
        "name": "Marvel Cinematic Universe (MCU)",
        "studio": "Marvel Studios",
        "accent_color": "#ed1d24",
        "is_featured": True,
        "description": (
            "The largest shared superhero universe in film history. "
            "From Iron Man to the multiverse saga, everything is connected."
        ),
        "titles": [
            ("Iron Man", 2008, "Tony Stark / Iron Man", "The film that started it all."),
            ("The Incredible Hulk", 2008, "Bruce Banner / Hulk", ""),
            ("Iron Man 2", 2010, "Tony Stark", ""),
            ("Thor", 2011, "Thor", ""),
            ("Captain America: The First Avenger", 2011, "Steve Rogers", ""),
            ("The Avengers", 2012, "Ensemble", "The first crossover event."),
            ("Iron Man 3", 2013, "Tony Stark", ""),
            ("Thor: The Dark World", 2013, "Thor", ""),
            ("Captain America: The Winter Soldier", 2014, "Steve Rogers", ""),
            ("Guardians of the Galaxy", 2014, "Peter Quill / Star-Lord", ""),
            ("Avengers: Age of Ultron", 2015, "Ensemble", ""),
            ("Ant-Man", 2015, "Scott Lang", ""),
            ("Captain America: Civil War", 2016, "Ensemble", ""),
            ("Doctor Strange", 2016, "Stephen Strange", ""),
            ("Guardians of the Galaxy Vol. 2", 2017, "Peter Quill", ""),
            ("Spider-Man: Homecoming", 2017, "Peter Parker", ""),
            ("Thor: Ragnarok", 2017, "Thor", ""),
            ("Black Panther", 2018, "T'Challa", ""),
            ("Avengers: Infinity War", 2018, "Ensemble", ""),
            ("Ant-Man and the Wasp", 2018, "Scott Lang", ""),
            ("Captain Marvel", 2019, "Carol Danvers", ""),
            ("Avengers: Endgame", 2019, "Ensemble", "The Infinity Saga conclusion."),
        ],
    },

    # ------------------------------------------------------
    # MONSTERVERSE
    # ------------------------------------------------------
    {
        "name": "MonsterVerse",
        "studio": "Legendary Pictures / Warner Bros.",
        "accent_color": "#22c55e",
        "is_featured": False,
        "description": (
            "A shared universe of giant monsters (kaiju). Godzilla, Kong, "
            "and other Titans battle for dominance across the globe."
        ),
        "titles": [
            ("Godzilla", 2014, "Godzilla", ""),
            ("Kong: Skull Island", 2017, "Kong", ""),
            ("Godzilla: King of the Monsters", 2019, "Godzilla", ""),
            ("Godzilla vs. Kong", 2021, "Godzilla & Kong", ""),
            ("Godzilla x Kong: The New Empire", 2024, "Godzilla & Kong", ""),
        ],
    },

    # ------------------------------------------------------
    # THE CONJURING UNIVERSE
    # ------------------------------------------------------
    {
        "name": "The Conjuring Universe",
        "studio": "New Line Cinema / Warner Bros.",
        "accent_color": "#8b5cf6",
        "is_featured": False,
        "description": (
            "Interconnected supernatural horror films built around the "
            "real-life paranormal investigators Ed and Lorraine Warren."
        ),
        "titles": [
            ("The Conjuring", 2013, "Ed & Lorraine Warren", ""),
            ("Annabelle", 2014, "Annabelle", ""),
            ("The Conjuring 2", 2016, "Ed & Lorraine Warren", ""),
            ("Annabelle: Creation", 2017, "Annabelle", ""),
            ("The Nun", 2018, "Valak", ""),
            ("The Curse of La Llorona", 2019, "Llorona", ""),
            ("Annabelle Comes Home", 2019, "Annabelle", ""),
            ("The Conjuring: The Devil Made Me Do It", 2021, "Ed & Lorraine Warren", ""),
        ],
    },

    # ------------------------------------------------------
    # MIDDLE-EARTH
    # ------------------------------------------------------
    {
        "name": "Middle-earth",
        "studio": "New Line Cinema / Warner Bros.",
        "accent_color": "#a16207",
        "is_featured": False,
        "description": (
            "Peter Jackson's epic adaptation of J.R.R. Tolkien's legendarium — "
            "The Lord of the Rings and The Hobbit trilogies."
        ),
        "titles": [
            ("The Lord of the Rings: The Fellowship of the Ring", 2001, "Frodo", ""),
            ("The Lord of the Rings: The Two Towers", 2002, "Frodo", ""),
            ("The Lord of the Rings: The Return of the King", 2003, "Frodo", ""),
            ("The Hobbit: An Unexpected Journey", 2012, "Bilbo Baggins", ""),
            ("The Hobbit: The Desolation of Smaug", 2013, "Bilbo Baggins", ""),
            ("The Hobbit: The Battle of the Five Armies", 2014, "Bilbo Baggins", ""),
        ],
    },

    # ------------------------------------------------------
    # JOHN WICK
    # ------------------------------------------------------
    {
        "name": "John Wick",
        "studio": "Lionsgate",
        "accent_color": "#dc2626",
        "is_featured": False,
        "description": (
            "Keanu Reeves as the legendary hitman pulled back into the "
            "underworld he tried to leave behind."
        ),
        "titles": [
            ("John Wick", 2014, "John Wick", ""),
            ("John Wick: Chapter 2", 2017, "John Wick", ""),
            ("John Wick: Chapter 3 – Parabellum", 2019, "John Wick", ""),
            ("John Wick: Chapter 4", 2023, "John Wick", ""),
        ],
    },

    # ------------------------------------------------------
    # FAST & FURIOUS
    # ------------------------------------------------------
    {
        "name": "Fast & Furious",
        "studio": "Universal Pictures",
        "accent_color": "#0ea5e9",
        "is_featured": False,
        "description": (
            "From illegal street racing to globe-trotting heists, the "
            "ever-expanding Fast family saga."
        ),
        "titles": [
            ("The Fast and the Furious", 2001, "Dominic Toretto / Brian O'Conner", ""),
            ("2 Fast 2 Furious", 2003, "Brian O'Conner", ""),
            ("The Fast and the Furious: Tokyo Drift", 2006, "Han", ""),
            ("Fast & Furious", 2009, "Dominic Toretto", ""),
            ("Fast Five", 2011, "Dominic Toretto", "The heist pivot point."),
            ("Fast & Furious 6", 2013, "Dominic Toretto", ""),
            ("Furious 7", 2015, "Dominic Toretto", ""),
            ("The Fate of the Furious", 2017, "Dominic Toretto", ""),
            ("F9", 2021, "Dominic Toretto", ""),
            ("Fast X", 2023, "Dominic Toretto", ""),
        ],
    },

    # ------------------------------------------------------
    # MISSION: IMPOSSIBLE
    # ------------------------------------------------------
    {
        "name": "Mission: Impossible",
        "studio": "Paramount Pictures",
        "accent_color": "#f43f5e",
        "is_featured": False,
        "description": (
            "Tom Cruise as IMF agent Ethan Hunt, defusing global threats "
            "through increasingly death-defying practical stunts."
        ),
        "titles": [
            ("Mission: Impossible", 1996, "Ethan Hunt", ""),
            ("Mission: Impossible II", 2000, "Ethan Hunt", ""),
            ("Mission: Impossible III", 2006, "Ethan Hunt", ""),
            ("Mission: Impossible – Ghost Protocol", 2011, "Ethan Hunt", ""),
            ("Mission: Impossible – Rogue Nation", 2015, "Ethan Hunt", ""),
            ("Mission: Impossible – Fallout", 2018, "Ethan Hunt", ""),
            ("Mission: Impossible – Dead Reckoning Part One", 2023, "Ethan Hunt", ""),
        ],
    },

    # ------------------------------------------------------
    # WIZARDING WORLD
    # ------------------------------------------------------
    {
        "name": "Wizarding World",
        "studio": "Warner Bros.",
        "accent_color": "#7c3aed",
        "is_featured": False,
        "description": (
            "J.K. Rowling's magical universe — the Harry Potter saga "
            "and the Fantastic Beasts prequels."
        ),
        "titles": [
            ("Harry Potter and the Philosopher's Stone", 2001, "Harry Potter", ""),
            ("Harry Potter and the Chamber of Secrets", 2002, "Harry Potter", ""),
            ("Harry Potter and the Prisoner of Azkaban", 2004, "Harry Potter", ""),
            ("Harry Potter and the Goblet of Fire", 2005, "Harry Potter", ""),
            ("Harry Potter and the Order of the Phoenix", 2007, "Harry Potter", ""),
            ("Harry Potter and the Half-Blood Prince", 2009, "Harry Potter", ""),
            ("Harry Potter and the Deathly Hallows – Part 1", 2010, "Harry Potter", ""),
            ("Harry Potter and the Deathly Hallows – Part 2", 2011, "Harry Potter", ""),
        ],
    },
]


class Command(BaseCommand):
    help = "Seed popular cinematic universes and auto-link existing movies."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete existing universes before re-seeding.",
        )

    @transaction.atomic
    def handle(self, *args, **opts):
        if opts["reset"]:
            self.stdout.write(self.style.WARNING("Resetting existing universes…"))
            CinematicUniverse.objects.all().delete()

        total_created = 0
        total_linked = 0
        total_missing = 0

        for spec in UNIVERSES:
            universe, u_created = CinematicUniverse.objects.update_or_create(
                slug=slugify(spec["name"]),
                defaults={
                    "name": spec["name"],
                    "studio": spec.get("studio", ""),
                    "accent_color": spec.get("accent_color", "#e50914"),
                    "is_featured": spec.get("is_featured", False),
                    "description": spec.get("description", ""),
                    "logo_url": spec.get("logo_url") or None,
                    "backdrop_url": spec.get("backdrop_url") or None,
                },
            )

            status = "created" if u_created else "updated"
            self.stdout.write(self.style.SUCCESS(
                f"  [{status}] {universe.name}"
            ))

            for order, (title, year, character, notes) in enumerate(spec["titles"], start=1):
                # Try to find a matching movie in the DB
                movie = (
                    TelegramMovie.objects.filter(title__iexact=title, year=year).first()
                    or TelegramMovie.objects.filter(title__icontains=title, year=year).first()
                    or TelegramMovie.objects.filter(title__iexact=title).first()
                    or TelegramMovie.objects.filter(title__icontains=title).first()
                )

                membership, created = UniverseMembership.objects.update_or_create(
                    universe=universe,
                    title=title,
                    year=year,
                    defaults={
                        "watch_order": order,
                        "character_name": character,
                        "notes": notes,
                        "movie": movie,
                    },
                )

                if movie:
                    total_linked += 1
                    mark = "✓"
                    colour = self.style.SUCCESS
                else:
                    total_missing += 1
                    mark = "·"
                    colour = self.style.WARNING

                self.stdout.write(colour(
                    f"    {mark} #{order:>2}  {title} ({year})"
                    + (f" → linked to #{movie.id}" if movie else " → not in DB yet")
                ))

            total_created += 1

        self.stdout.write(self.style.SUCCESS(
            f"\nDone. "
            f"{total_created} universes · "
            f"{total_linked} titles linked · "
            f"{total_missing} waiting for upload."
        ))
        self.stdout.write(
            "\nWhen a missing movie gets uploaded later, re-run:\n"
            "    python manage.py seed_universes\n"
            "…to auto-link it. Or link it manually in Django admin."
        )