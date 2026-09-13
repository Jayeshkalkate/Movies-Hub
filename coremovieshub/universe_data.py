# coremovieshub/universe_data.py
"""
Single source of truth for the cinematic-universe registry.

Each entry describes one shared universe and its canonical title list, in
watch order. Two things use this data:

  1. `coremovieshub/management/commands/seed_universes.py`
       — one-time/manual seeding of the CinematicUniverse rows and a first
         link pass against whatever is already in the database.

  2. `coremovieshub/services/universe_linker.py`
       — the automatic, real-time matcher that runs every time a movie is
         saved (Telegram bot forward, web CMS upload, or historical
         backfill), so new universes only need to be added HERE and they
         start auto-linking immediately — no code changes anywhere else.

To add a new universe: copy one of the blocks below, fill in the fields,
and add each title as (title, year, character_name, notes).
"""

UNIVERSES = [
    # ------------------------------------------------------
    # BAAHUBALI UNIVERSE
    # ------------------------------------------------------
    {
        "name": "Baahubali Universe",
        "studio": "Arka Media Works",
        "accent_color": "#c9a227",
        "is_featured": True,
        "description": (
            "S.S. Rajamouli's epic saga of the kingdom of Mahishmati — the "
            "two-part live-action epic Baahubali, plus the animated prequel "
            "series that expands the mythology around it."
        ),
        "titles": [
            (
                "Baahubali: The Beginning", 2015,
                "Shivudu / Amarendra Baahubali",
                "Where the legend begins — a young man raised in a waterfall "
                "village discovers his royal destiny.",
            ),
            (
                "Baahubali: The Conclusion", 2017,
                "Mahendra Baahubali",
                "The epic conclusion — the question everyone was asking, "
                "'Why did Kattappa kill Baahubali?', finally answered.",
            ),
            (
                "Baahubali: The Lost Legends", 2017,
                "Various (animated prequel cast)",
                "Animated prequel series (2017–2020) filling in the "
                "backstory between the two films.",
            ),
        ],
    },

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
            ("Alpha", 2025, "Alpha", "The universe's first female-led entry."),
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
    # KANTARA UNIVERSE
    # ------------------------------------------------------
    {
        "name": "Kantara Universe",
        "studio": "Hombale Films",
        "accent_color": "#8a5a2c",
        "is_featured": True,
        "description": (
            "Rishab Shetty's earthy, myth-soaked saga of the Kaadubettu "
            "village, its forest deity, and the tribal families sworn to "
            "protect the land from greed and betrayal."
        ),
        "titles": [
            (
                "Kantara", 2022, "Shiva",
                "A young tribal man reluctantly dons his ancestors' "
                "traditions to seek justice.",
            ),
            (
                "Kantara: Chapter 1 - A Legend", 2025, "Berme",
                "A prequel unearthing the legend that started the "
                "Kaadubettu village's bond with the forest spirit.",
            ),
        ],
    },

    # ------------------------------------------------------
    # KALKI CINEMATIC UNIVERSE
    # ------------------------------------------------------
    {
        "name": "Kalki Cinematic Universe",
        "studio": "Vyjayanthi Movies / Swapna Cinema",
        "accent_color": "#c97b1e",
        "is_featured": False,
        "description": (
            "Nag Ashwin's sprawling sci-fi mythology set in the "
            "post-apocalyptic city of Kasi, blending the Mahabharata with "
            "far-future dystopia."
        ),
        "titles": [
            (
                "Kalki 2898 AD", 2024, "Bhairava",
                "A pregnant woman comes under an immortal warrior's "
                "protection while being hunted by bounty hunters.",
            ),
        ],
    },

    # ------------------------------------------------------
    # ADITYA DHAR CINEMATIC UNIVERSE
    # ------------------------------------------------------
    {
        "name": "Aditya Dhar Cinematic Universe",
        "studio": "RSVP Movies / Zee Studios",
        "accent_color": "#4b5320",
        "is_featured": True,
        "description": (
            "Aditya Dhar's world of soldiers, spies and gangsters — "
            "starting with a surgical-strike thriller and expanding into "
            "the underworld saga of Dhurandhar."
        ),
        "titles": [
            (
                "Uri: The Surgical Strike", 2019, "Major Vihaan Singh Shergill",
                "An elite Para Special Forces unit executes a high-stakes "
                "retaliatory strike across the border.",
            ),
            (
                "Dhurandhar", 2025, "Dhurandhar",
                "A high-octane espionage thriller expanding Aditya Dhar's "
                "world into the underworld.",
            ),
        ],
    },

    # ------------------------------------------------------
    # MADDOCK SUPERNATURAL UNIVERSE
    # ------------------------------------------------------
    {
        "name": "Maddock Supernatural Universe",
        "studio": "Maddock Films",
        "accent_color": "#6d28d9",
        "is_featured": True,
        "description": (
            "Dinesh Vijan's horror-comedy franchise, weaving small-town "
            "Indian folklore — Stree, Bhediya, Munjya and beyond — into "
            "one shared universe of spirits and monsters."
        ),
        "titles": [
            (
                "Stree", 2018, "Vicky",
                "The menfolk of Chanderi live in fear of a spirit named "
                "'Stree' who abducts men in the night.",
            ),
            (
                "Bhediya", 2022, "Bhaskar",
                "A man bitten in the forests of Arunachal Pradesh begins "
                "transforming into a werewolf.",
            ),
            (
                "Munjya", 2024, "Bittu",
                "A young man is haunted by a vengeful spirit tied to his "
                "family's past.",
            ),
            (
                "Stree 2", 2024, "Vicky",
                "The town of Chanderi faces a new, headless threat as "
                "Stree returns.",
            ),
            (
                "Thama", 2025, "Thama",
                "The latest entry pulling the shared universe's spirits "
                "further together.",
            ),
        ],
    },

    # ------------------------------------------------------
    # PRASANTH VARMA CINEMATIC UNIVERSE (PVCU)
    # ------------------------------------------------------
    {
        "name": "Prasanth Varma Cinematic Universe (PVCU)",
        "studio": "Prasanth Varma Pictures / Primeshow Entertainment",
        "accent_color": "#b91c1c",
        "is_featured": False,
        "description": (
            "Telugu director Prasanth Varma's superhero mythology set in "
            "the fictional town of Anjanadri, starting with a modern-day "
            "Hanuman origin story."
        ),
        "titles": [
            (
                "Hanu Man", 2024, "Hanumanthu",
                "In the imaginary town of Anjanadri, the protagonist "
                "gains the powers of Hanuman and fights to protect it.",
            ),
        ],
    },

    # ------------------------------------------------------
    # LOKAH CINEMATIC UNIVERSE
    # ------------------------------------------------------
    {
        "name": "Lokah Cinematic Universe",
        "studio": "Wayfarer Films",
        "accent_color": "#0f766e",
        "is_featured": False,
        "description": (
            "Dulquer Salmaan's Wayfarer Films banner launches a Malayalam "
            "shared universe of superpowered women, beginning with "
            "Chandra's arrival in Bengaluru."
        ),
        "titles": [
            (
                "Lokah Chapter One: Chandra", 2025, "Chandra",
                "Chandra arrives in Bengaluru with a mission; her "
                "neighbour Sunny is drawn into unravelling her mystery.",
            ),
        ],
    },

    # ------------------------------------------------------
    # MAHAVATAR CINEMATIC UNIVERSE
    # ------------------------------------------------------
    {
        "name": "Mahavatar Cinematic Universe",
        "studio": "Kleem Productions / Hombale Films",
        "accent_color": "#d97706",
        "is_featured": False,
        "description": (
            "An animated mythological universe dramatising Vishnu's ten "
            "avatars, beginning with Narsimha's battle against the demon "
            "Hiranyakashyap."
        ),
        "titles": [
            (
                "Mahavatar Narsimha", 2024, "Narsimha",
                "Vishnu manifests as Narsimha to defeat the demon "
                "Hiranyakashyap and restore balance.",
            ),
        ],
    },

    # ------------------------------------------------------
    # SANDEEP REDDY VANGA CINEMATIC UNIVERSE
    # ------------------------------------------------------
    {
        "name": "Sandeep Reddy Vanga Cinematic Universe",
        "studio": "T-Series / Cine1 Studios",
        "accent_color": "#991b1b",
        "is_featured": False,
        "description": (
            "Sandeep Reddy Vanga's raw, unapologetic character studies of "
            "flawed, short-fused men — from Kabir Singh's surgeon to "
            "Animal's Ranvijay."
        ),
        "titles": [
            (
                "Kabir Singh", 2019, "Kabir Singh",
                "An exalted but short-fused surgeon spirals into drugs, "
                "alcohol and rage after a turbulent breakup.",
            ),
            (
                "Animal", 2023, "Ranvijay Singh Balbir",
                "A son's obsessive devotion to his father spirals into "
                "unchecked violence.",
            ),
        ],
    },

    # ------------------------------------------------------
    # ASTRAVERSE
    # ------------------------------------------------------
    {
        "name": "Astraverse",
        "studio": "Star Studios / Dharma Productions",
        "accent_color": "#2563eb",
        "is_featured": False,
        "description": (
            "Ayan Mukerji's planned fantasy trilogy built around the "
            "Brahmastra — a weapon of immense energy fought over by "
            "forces of light and dark."
        ),
        "titles": [
            (
                "Brahmastra Part One: Shiva", 2022, "Shiva",
                "A DJ with superpowers and his ladylove protect the "
                "Brahmastra from dark forces closing in on them.",
            ),
        ],
    },

    # ------------------------------------------------------
    # VETRIMAARAN CINEMATIC UNIVERSE
    # ------------------------------------------------------
    {
        "name": "Vetrimaaran Cinematic Universe",
        "studio": "Grass Root Film Company",
        "accent_color": "#374151",
        "is_featured": False,
        "description": (
            "Vetrimaaran's gritty north-Chennai gangster saga, told "
            "through the eyes of ordinary men swept into gang warfare."
        ),
        "titles": [
            (
                "Vada Chennai", 2018, "Anbu",
                "A young carrom player in north Chennai becomes a "
                "reluctant participant in a war between rival gangs.",
            ),
        ],
    },

    # ------------------------------------------------------
    # RAJ & DK SPY UNIVERSE
    # ------------------------------------------------------
    {
        "name": "Raj & DK SPY Universe",
        "studio": "D2R Films",
        "accent_color": "#0369a1",
        "is_featured": False,
        "description": (
            "Raj & DK's interconnected spy-thriller universe of "
            "intelligence agents and forgers hiding double lives in "
            "plain sight."
        ),
        "titles": [
            (
                "The Family Man", 2019, "Srikant Tiwari",
                "A National Investigation Agency officer protects the "
                "nation from terrorism while keeping his family safe from "
                "his secret job.",
            ),
            (
                "Farzi", 2023, "Sunny",
                "A struggling artist turns to counterfeiting currency, "
                "drawing the attention of a task force.",
            ),
        ],
    },

    # ------------------------------------------------------
    # VASAN BALA CINEMATIC UNIVERSE
    # ------------------------------------------------------
    {
        "name": "Vasan Bala Cinematic Universe",
        "studio": "Andolan Films",
        "accent_color": "#be185d",
        "is_featured": False,
        "description": (
            "Vasan Bala's loosely linked universe of oddball martial-arts "
            "misfits and outsiders, starting with a boy who feels no "
            "pain."
        ),
        "titles": [
            (
                "Mard Ko Dard Nahin Hota", 2018, "Surya",
                "A young man with a rare condition that stops him "
                "feeling pain sets out to learn martial arts and hunt "
                "down muggers.",
            ),
            (
                "Monica, O My Darling", 2022, "Jayant Arkhedkar",
                "A darkly comic murder mystery set inside a robotics "
                "company.",
            ),
            (
                "Jigra", 2024, "Satya",
                "A sister risks everything to break her brother out of a "
                "foreign prison.",
            ),
        ],
    },

    # ------------------------------------------------------
    # HIT UNIVERSE
    # ------------------------------------------------------
    {
        "name": "HIT Universe",
        "studio": "Wall Poster Cinema",
        "accent_color": "#1e3a8a",
        "is_featured": False,
        "description": (
            "Sailesh Kolanu's procedural franchise following different "
            "officers of the Homicide Intervention Team across separate, "
            "self-contained cases."
        ),
        "titles": [
            (
                "HIT: The First Case", 2020, "Vikram",
                "A Homicide Intervention Team officer battling panic "
                "attacks races to rescue a missing woman.",
            ),
            (
                "HIT: The Second Case", 2022, "Krishna Dev",
                "A new HIT officer investigates a serial-kidnapping case "
                "in Andhra Pradesh.",
            ),
            (
                "HIT: The Third Case", 2025, "Arjun Sarkaar",
                "The HIT team's newest case pulls in a fresh officer and "
                "a fresh trail of bodies.",
            ),
        ],
    },

    # ------------------------------------------------------
    # NARTHAN CINEMATIC UNIVERSE
    # ------------------------------------------------------
    {
        "name": "Narthan Cinematic Universe",
        "studio": "KRG Studios",
        "accent_color": "#78350f",
        "is_featured": False,
        "description": (
            "Director Narthan's Kannada underworld saga set around the "
            "crime-ridden town of Ronapura."
        ),
        "titles": [
            (
                "Mufti", 2017, "Rudra / Rudra Gowda",
                "An undercover cop enters Ronapura, a town taken over by "
                "a don, where his safety may be compromised.",
            ),
            (
                "Bhairathi Ranagal", 2024, "Bhairathi Ranagal",
                "The rise of a fierce enforcer tied to Ronapura's "
                "underworld, expanding the Mufti timeline.",
            ),
        ],
    },

    # ------------------------------------------------------
    # SRINIVAS - HEIST UNIVERSE
    # ------------------------------------------------------
    {
        "name": "Srinivas - Heist Universe",
        "studio": "M.G. Srinivas Productions",
        "accent_color": "#525252",
        "is_featured": False,
        "description": (
            "Director M.G. Srinivas's Kannada heist-thriller universe of "
            "wrongly accused men, cunning advocates and elaborate cons."
        ),
        "titles": [
            (
                "Birbal Trilogy: Case 1 - Finding Vajramuni", 2019, "Birbal",
                "A man wrongly accused of murder is helped by an advocate "
                "facing various threats during the investigation.",
            ),
            (
                "Ghost", 2023, "Vikram",
                "A vigilante hunts down criminals who exploit legal "
                "loopholes, in a case that ties back to the same world.",
            ),
        ],
    },

    # ------------------------------------------------------
    # ROHIT SHETTY'S COP UNIVERSE
    # ------------------------------------------------------
    {
        "name": "Rohit Shetty's Cop Universe",
        "studio": "Rohit Shetty Picturez / Reliance Entertainment",
        "accent_color": "#1d4ed8",
        "is_featured": True,
        "description": (
            "Rohit Shetty's high-octane franchise of Mumbai Police "
            "officers — Singham, Simmba, Sooryavanshi and more — crossing "
            "over into one shared cop universe."
        ),
        "titles": [
            (
                "Singham", 2011, "Bajirao Singham",
                "Honest inspector Bajirao Singham faces off against a "
                "powerful racketeer after a public humiliation.",
            ),
            (
                "Singham Returns", 2014, "Bajirao Singham",
                "Singham takes on a corrupt godman and a scheming "
                "politician.",
            ),
            (
                "Simmba", 2018, "Sangram 'Simmba' Bhalerao",
                "A corrupt cop's crisis of conscience after tragedy "
                "strikes someone close to him.",
            ),
            (
                "Sooryavanshi", 2021, "DCP Veer Sooryavanshi",
                "The anti-terrorism squad chief races to stop a "
                "sleeper-cell plot years in the making.",
            ),
            (
                "Indian Police Force", 2024, "ACP Vikram Bakshi",
                "A Delhi Police anti-terror unit hunts a mastermind "
                "behind a wave of bombings.",
            ),
            (
                "Singham Again", 2024, "Bajirao Singham",
                "The cop universe's biggest crossover yet, uniting "
                "Singham, Simmba and Sooryavanshi.",
            ),
        ],
    },

    # ------------------------------------------------------
    # SHANKAR CINEMATIC UNIVERSE
    # ------------------------------------------------------
    {
        "name": "Shankar Cinematic Universe",
        "studio": "Lyca Productions",
        "accent_color": "#065f46",
        "is_featured": False,
        "description": (
            "Director Shankar's vigilante-justice saga, following an "
            "aging freedom fighter's one-man war on corruption across "
            "generations."
        ),
        "titles": [
            (
                "Indian", 1996, "Senapathy / Chandru",
                "A veteran freedom fighter enraged by rising corruption "
                "murders wrongdoers one by one using an ancient martial "
                "art.",
            ),
            (
                "Indian 2", 2024, "Senapathy",
                "Senapathy returns from hiding to take on a new "
                "generation of corrupt officials.",
            ),
            (
                "Game Changer", 2025, "Ram Nandan",
                "An honest IAS officer's fight against political "
                "corruption, set in Shankar's larger moral universe.",
            ),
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

    # ------------------------------------------------------
    # DC EXTENDED UNIVERSE (DCEU)
    # ------------------------------------------------------
    {
        "name": "DC Extended Universe (DCEU)",
        "studio": "DC Films / Warner Bros.",
        "accent_color": "#1e40af",
        "is_featured": False,
        "description": (
            "Warner Bros.' shared universe of DC superheroes, running "
            "from Superman's return to a many-worlds finale before the "
            "franchise was relaunched as the DC Universe."
        ),
        "titles": [
            ("Man of Steel", 2013, "Superman", ""),
            ("Batman v Superman: Dawn of Justice", 2016, "Batman / Superman", ""),
            ("Suicide Squad", 2016, "Ensemble", ""),
            ("Wonder Woman", 2017, "Diana Prince", ""),
            ("Justice League", 2017, "Ensemble", ""),
            ("Aquaman", 2018, "Arthur Curry", ""),
            ("Shazam!", 2019, "Billy Batson", ""),
            ("Birds of Prey", 2020, "Harley Quinn", ""),
            ("Wonder Woman 1984", 2020, "Diana Prince", ""),
            ("Zack Snyder's Justice League", 2021, "Ensemble", ""),
            ("The Suicide Squad", 2021, "Ensemble", ""),
            ("Black Adam", 2022, "Teth-Adam", ""),
            ("Shazam! Fury of the Gods", 2023, "Billy Batson", ""),
            ("Aquaman and the Lost Kingdom", 2023, "Arthur Curry", "The DCEU's closing chapter."),
        ],
    },

    # ------------------------------------------------------
    # STAR WARS (SEQUEL & ANTHOLOGY ERA)
    # ------------------------------------------------------
    {
        "name": "Star Wars (Sequel & Anthology Era)",
        "studio": "Lucasfilm / Disney",
        "accent_color": "#facc15",
        "is_featured": False,
        "description": (
            "The 2010s revival of George Lucas's galaxy far, far away — "
            "the Skywalker sequel trilogy plus the standalone anthology "
            "films."
        ),
        "titles": [
            ("Star Wars: The Force Awakens", 2015, "Rey", ""),
            ("Rogue One: A Star Wars Story", 2016, "Jyn Erso", ""),
            ("Star Wars: The Last Jedi", 2017, "Rey", ""),
            ("Solo: A Star Wars Story", 2018, "Han Solo", ""),
            ("Star Wars: The Rise of Skywalker", 2019, "Rey", "Closes the Skywalker saga."),
        ],
    },

    # ------------------------------------------------------
    # JURASSIC WORLD
    # ------------------------------------------------------
    {
        "name": "Jurassic World",
        "studio": "Universal Pictures / Amblin",
        "accent_color": "#15803d",
        "is_featured": False,
        "description": (
            "The 2010s revival of Jurassic Park — a new dinosaur theme "
            "park, its collapse, and the fallout of dinosaurs loose in "
            "the world."
        ),
        "titles": [
            ("Jurassic World", 2015, "Owen Grady", ""),
            ("Jurassic World: Fallen Kingdom", 2018, "Owen Grady", ""),
            ("Jurassic World Dominion", 2022, "Owen Grady", "Reunites the original Jurassic Park trio."),
        ],
    },

    # ------------------------------------------------------
    # TRANSFORMERS
    # ------------------------------------------------------
    {
        "name": "Transformers",
        "studio": "Paramount Pictures / Hasbro",
        "accent_color": "#dc2626",
        "is_featured": False,
        "description": (
            "Michael Bay's live-action Transformers saga, following "
            "Sam Witwicky and later Cade Yeager through the Autobot–"
            "Decepticon war on Earth."
        ),
        "titles": [
            ("Transformers", 2007, "Sam Witwicky", ""),
            ("Transformers: Revenge of the Fallen", 2009, "Sam Witwicky", ""),
            ("Transformers: Dark of the Moon", 2011, "Sam Witwicky", ""),
            ("Transformers: Age of Extinction", 2014, "Cade Yeager", ""),
            ("Transformers: The Last Knight", 2017, "Cade Yeager", ""),
            ("Bumblebee", 2018, "Charlie Watson", "A standalone prequel."),
            ("Transformers: Rise of the Beasts", 2023, "Noah Diaz", ""),
        ],
    },

    # ------------------------------------------------------
    # ROCKY / CREED
    # ------------------------------------------------------
    {
        "name": "Rocky / Creed",
        "studio": "MGM / Warner Bros.",
        "accent_color": "#b91c1c",
        "is_featured": False,
        "description": (
            "Sylvester Stallone's boxing saga passes the gloves from "
            "Rocky Balboa to Adonis Creed, son of his late friend and "
            "rival Apollo Creed."
        ),
        "titles": [
            ("Creed", 2015, "Adonis Creed", ""),
            ("Creed II", 2018, "Adonis Creed", ""),
            ("Creed III", 2023, "Adonis Creed", ""),
        ],
    },

    # ------------------------------------------------------
    # STAR TREK (KELVIN TIMELINE)
    # ------------------------------------------------------
    {
        "name": "Star Trek (Kelvin Timeline)",
        "studio": "Paramount Pictures / Bad Robot",
        "accent_color": "#0891b2",
        "is_featured": False,
        "description": (
            "J.J. Abrams' rebooted, alternate-timeline take on the "
            "original USS Enterprise crew."
        ),
        "titles": [
            ("Star Trek", 2009, "James T. Kirk", ""),
            ("Star Trek Into Darkness", 2013, "James T. Kirk", ""),
            ("Star Trek Beyond", 2016, "James T. Kirk", ""),
        ],
    },

    # ------------------------------------------------------
    # SONY'S SPIDER-MAN UNIVERSE (SSU)
    # ------------------------------------------------------
    {
        "name": "Sony's Spider-Man Universe (SSU)",
        "studio": "Sony Pictures",
        "accent_color": "#111827",
        "is_featured": False,
        "description": (
            "Sony's villain-centric universe built around Spider-Man's "
            "rogues gallery, kept deliberately separate from the MCU's "
            "web-slinger."
        ),
        "titles": [
            ("Venom", 2018, "Eddie Brock / Venom", ""),
            ("Venom: Let There Be Carnage", 2021, "Eddie Brock / Venom", ""),
            ("Morbius", 2022, "Michael Morbius", ""),
            ("Venom: The Last Dance", 2024, "Eddie Brock / Venom", ""),
            ("Kraven the Hunter", 2024, "Sergei Kravinoff", ""),
        ],
    },

    # ------------------------------------------------------
    # X-MEN UNIVERSE (20TH CENTURY FOX)
    # ------------------------------------------------------
    {
        "name": "X-Men Universe (20th Century Fox)",
        "studio": "20th Century Fox / Marvel Entertainment",
        "accent_color": "#374151",
        "is_featured": False,
        "description": (
            "Fox's two-decade run of mutant superhero films, spanning "
            "the original trilogy, the First Class prequels, and the "
            "Deadpool and Wolverine spin-offs."
        ),
        "titles": [
            ("X-Men", 2000, "Wolverine", ""),
            ("X2", 2003, "Wolverine", ""),
            ("X-Men: The Last Stand", 2006, "Wolverine", ""),
            ("X-Men: First Class", 2011, "Professor X / Magneto", ""),
            ("The Wolverine", 2013, "Wolverine", ""),
            ("X-Men: Days of Future Past", 2014, "Wolverine", ""),
            ("Deadpool", 2016, "Wade Wilson", ""),
            ("X-Men: Apocalypse", 2016, "Professor X / Magneto", ""),
            ("Logan", 2017, "Wolverine", ""),
            ("Deadpool 2", 2018, "Wade Wilson", ""),
            ("Dark Phoenix", 2019, "Jean Grey", ""),
            ("The New Mutants", 2020, "Dani Moonstar", ""),
        ],
    },

    # ------------------------------------------------------
    # HALLOWEEN (BLUMHOUSE TRILOGY)
    # ------------------------------------------------------
    {
        "name": "Halloween (Blumhouse Trilogy)",
        "studio": "Blumhouse Productions / Universal",
        "accent_color": "#f97316",
        "is_featured": False,
        "description": (
            "David Gordon Green's direct-sequel trilogy that ignores "
            "every prior sequel and pits an aging Laurie Strode against "
            "Michael Myers one final time."
        ),
        "titles": [
            ("Halloween", 2018, "Laurie Strode", ""),
            ("Halloween Kills", 2021, "Laurie Strode", ""),
            ("Halloween Ends", 2022, "Laurie Strode", ""),
        ],
    },

    # ------------------------------------------------------
    # DESPICABLE ME / MINIONS
    # ------------------------------------------------------
    {
        "name": "Despicable Me / Minions",
        "studio": "Illumination / Universal",
        "accent_color": "#eab308",
        "is_featured": False,
        "description": (
            "Illumination's animated franchise following reformed "
            "supervillain Gru, his adopted daughters, and his army of "
            "yellow Minions."
        ),
        "titles": [
            ("Despicable Me", 2010, "Gru", ""),
            ("Despicable Me 2", 2013, "Gru", ""),
            ("Minions", 2015, "Minions", ""),
            ("Despicable Me 3", 2017, "Gru", ""),
            ("Minions: The Rise of Gru", 2022, "Gru", ""),
            ("Despicable Me 4", 2024, "Gru", ""),
        ],
    },

    # ------------------------------------------------------
    # ICE AGE
    # ------------------------------------------------------
    {
        "name": "Ice Age",
        "studio": "Blue Sky Studios / 20th Century Fox",
        "accent_color": "#38bdf8",
        "is_featured": False,
        "description": (
            "A prehistoric herd of mismatched animals — a mammoth, a "
            "sloth, and a sabertooth — navigate the Ice Age together, "
            "alongside a relentlessly unlucky acorn-chasing squirrel."
        ),
        "titles": [
            ("Ice Age", 2002, "Manny", ""),
            ("Ice Age: The Meltdown", 2006, "Manny", ""),
            ("Ice Age: Dawn of the Dinosaurs", 2009, "Manny", ""),
            ("Ice Age: Continental Drift", 2012, "Manny", ""),
            ("Ice Age: Collision Course", 2016, "Manny", ""),
        ],
    },

    # ------------------------------------------------------
    # KUNG FU PANDA
    # ------------------------------------------------------
    {
        "name": "Kung Fu Panda",
        "studio": "DreamWorks Animation",
        "accent_color": "#ca8a04",
        "is_featured": False,
        "description": (
            "A clumsy panda becomes China's legendary Dragon Warrior, "
            "training under Master Shifu alongside the Furious Five."
        ),
        "titles": [
            ("Kung Fu Panda", 2008, "Po", ""),
            ("Kung Fu Panda 2", 2011, "Po", ""),
            ("Kung Fu Panda 3", 2016, "Po", ""),
            ("Kung Fu Panda 4", 2024, "Po", ""),
        ],
    },

    # ------------------------------------------------------
    # HOW TO TRAIN YOUR DRAGON
    # ------------------------------------------------------
    {
        "name": "How to Train Your Dragon",
        "studio": "DreamWorks Animation",
        "accent_color": "#0d9488",
        "is_featured": False,
        "description": (
            "A young Viking, Hiccup, befriends a dragon named Toothless "
            "and reshapes the relationship between his tribe and the "
            "dragons of Berk."
        ),
        "titles": [
            ("How to Train Your Dragon", 2010, "Hiccup", ""),
            ("How to Train Your Dragon 2", 2014, "Hiccup", ""),
            ("How to Train Your Dragon: The Hidden World", 2019, "Hiccup", ""),
        ],
    },

    # ------------------------------------------------------
    # THE HUNGER GAMES
    # ------------------------------------------------------
    {
        "name": "The Hunger Games",
        "studio": "Lionsgate",
        "accent_color": "#7f1d1d",
        "is_featured": False,
        "description": (
            "Suzanne Collins's dystopian saga of Katniss Everdeen's "
            "rebellion against the Capitol, plus a prequel set decades "
            "earlier."
        ),
        "titles": [
            ("The Hunger Games", 2012, "Katniss Everdeen", ""),
            ("The Hunger Games: Catching Fire", 2013, "Katniss Everdeen", ""),
            ("The Hunger Games: Mockingjay - Part 1", 2014, "Katniss Everdeen", ""),
            ("The Hunger Games: Mockingjay - Part 2", 2015, "Katniss Everdeen", ""),
            ("The Hunger Games: The Ballad of Songbirds & Snakes", 2023, "Coriolanus Snow", "A prequel decades before Katniss."),
        ],
    },

    # ------------------------------------------------------
    # KINGSMAN
    # ------------------------------------------------------
    {
        "name": "Kingsman",
        "studio": "Marv Studios / 20th Century Studios",
        "accent_color": "#1e293b",
        "is_featured": False,
        "description": (
            "Matthew Vaughn's tongue-in-cheek spy franchise centred on "
            "an independent, impeccably dressed British intelligence "
            "agency."
        ),
        "titles": [
            ("Kingsman: The Secret Service", 2014, "Eggsy", ""),
            ("Kingsman: The Golden Circle", 2017, "Eggsy", ""),
            ("The King's Man", 2021, "Duke of Oxford", "A prequel set during World War I."),
        ],
    },

    # ------------------------------------------------------
    # BOURNE
    # ------------------------------------------------------
    {
        "name": "Bourne",
        "studio": "Universal Pictures",
        "accent_color": "#4b5563",
        "is_featured": False,
        "description": (
            "Robert Ludlum's amnesiac black-ops assassin Jason Bourne "
            "uncovers the conspiracy behind his own creation."
        ),
        "titles": [
            ("The Bourne Identity", 2002, "Jason Bourne", ""),
            ("The Bourne Supremacy", 2004, "Jason Bourne", ""),
            ("The Bourne Ultimatum", 2007, "Jason Bourne", ""),
            ("Jason Bourne", 2016, "Jason Bourne", ""),
        ],
    },

    # ------------------------------------------------------
    # OCEAN'S
    # ------------------------------------------------------
    {
        "name": "Ocean's",
        "studio": "Warner Bros.",
        "accent_color": "#166534",
        "is_featured": False,
        "description": (
            "Steven Soderbergh's stylish heist franchise following Danny "
            "Ocean's crew of con artists, later spun off around an "
            "all-female crew."
        ),
        "titles": [
            ("Ocean's Eleven", 2001, "Danny Ocean", ""),
            ("Ocean's Twelve", 2004, "Danny Ocean", ""),
            ("Ocean's Thirteen", 2007, "Danny Ocean", ""),
            ("Ocean's 8", 2018, "Debbie Ocean", "A spin-off led by Danny's sister."),
        ],
    },

    # ------------------------------------------------------
    # PIRATES OF THE CARIBBEAN
    # ------------------------------------------------------
    {
        "name": "Pirates of the Caribbean",
        "studio": "Walt Disney Pictures",
        "accent_color": "#92400e",
        "is_featured": False,
        "description": (
            "Captain Jack Sparrow's swashbuckling, supernatural-tinged "
            "high-seas adventures across the Caribbean."
        ),
        "titles": [
            ("Pirates of the Caribbean: The Curse of the Black Pearl", 2003, "Jack Sparrow", ""),
            ("Pirates of the Caribbean: Dead Man's Chest", 2006, "Jack Sparrow", ""),
            ("Pirates of the Caribbean: At World's End", 2007, "Jack Sparrow", ""),
            ("Pirates of the Caribbean: On Stranger Tides", 2011, "Jack Sparrow", ""),
            ("Pirates of the Caribbean: Dead Men Tell No Tales", 2017, "Jack Sparrow", ""),
        ],
    },

    # ------------------------------------------------------
    # MAD MAX
    # ------------------------------------------------------
    {
        "name": "Mad Max",
        "studio": "Warner Bros. / Village Roadshow",
        "accent_color": "#7c2d12",
        "is_featured": False,
        "description": (
            "George Miller's post-apocalyptic wasteland saga of chrome, "
            "fury, and high-octane vehicular warfare."
        ),
        "titles": [
            ("Mad Max: Fury Road", 2015, "Max Rockatansky", ""),
            ("Furiosa: A Mad Max Saga", 2024, "Furiosa", "A prequel to Fury Road."),
        ],
    },

    # ------------------------------------------------------
    # IP MAN
    # ------------------------------------------------------
    {
        "name": "Ip Man",
        "studio": "Mandarin Films / Pegasus Motion Pictures",
        "accent_color": "#0f172a",
        "is_featured": False,
        "description": (
            "Donnie Yen's biographical martial-arts saga dramatising the "
            "life of the Wing Chun grandmaster who trained Bruce Lee."
        ),
        "titles": [
            ("Ip Man", 2008, "Ip Man", ""),
            ("Ip Man 2", 2010, "Ip Man", ""),
            ("Ip Man 3", 2015, "Ip Man", ""),
            ("Ip Man 4: The Finale", 2019, "Ip Man", ""),
        ],
    },

    # ------------------------------------------------------
    # TRAIN TO BUSAN UNIVERSE
    # ------------------------------------------------------
    {
        "name": "Train to Busan Universe",
        "studio": "Next Entertainment World",
        "accent_color": "#7f1d1d",
        "is_featured": False,
        "description": (
            "Yeon Sang-ho's Korean zombie-outbreak saga, from a besieged "
            "high-speed train to a devastated peninsula years later."
        ),
        "titles": [
            ("Train to Busan", 2016, "Seok-woo", ""),
            ("Peninsula", 2020, "Jung-seok", "Set four years after Train to Busan."),
        ],
    },

    # ============================================================
    # MORE FAMOUS INDIAN FRANCHISES / UNIVERSES
    # ============================================================

    # ------------------------------------------------------
    # KGF CINEMATIC UNIVERSE
    # ------------------------------------------------------
    {
        "name": "KGF Cinematic Universe",
        "studio": "Hombale Films",
        "accent_color": "#92400e",
        "is_featured": True,
        "description": (
            "Prashanth Neel's brutal, larger-than-life underworld saga — "
            "Rocky's rise through the Kolar Gold Fields, tied directly "
            "into Salaar's own empire through a shared post-credits "
            "reveal."
        ),
        "titles": [
            (
                "KGF: Chapter 1", 2018, "Rocky",
                "A poor boy's rise to power in the brutal underworld of "
                "the Kolar Gold Fields.",
            ),
            (
                "KGF: Chapter 2", 2022, "Rocky",
                "Rocky's name strikes fear as he battles rivals and the "
                "government to keep his empire.",
            ),
            (
                "Salaar: Part 1 - Ceasefire", 2023, "Deva",
                "A gang leader's vow to a dying friend pulls him back "
                "into a brutal battle for a kingdom of crime.",
            ),
        ],
    },

    # ------------------------------------------------------
    # PUSHPA FRANCHISE
    # ------------------------------------------------------
    {
        "name": "Pushpa Franchise",
        "studio": "Mythri Movie Makers",
        "accent_color": "#b45309",
        "is_featured": True,
        "description": (
            "Sukumar's red-sandalwood smuggling saga charting Pushpa "
            "Raj's rise from a lowly coolie to the most feared syndicate "
            "boss in the forest belt."
        ),
        "titles": [
            (
                "Pushpa: The Rise", 2021, "Pushpa Raj",
                "A labourer rises through the ranks of a red sandalwood "
                "smuggling syndicate.",
            ),
            (
                "Pushpa 2: The Rule", 2024, "Pushpa Raj",
                "Pushpa consolidates his empire as rivals and the law "
                "close in on him.",
            ),
        ],
    },

    # ------------------------------------------------------
    # KRRISH UNIVERSE
    # ------------------------------------------------------
    {
        "name": "Krrish Universe",
        "studio": "Film Kraft Productions (Rakesh Roshan)",
        "accent_color": "#0284c7",
        "is_featured": False,
        "description": (
            "Rakesh Roshan's homegrown superhero saga — from an alien "
            "encounter that gifts a father superpowers, to his son "
            "Krishna becoming India's own masked superhero, Krrish."
        ),
        "titles": [
            (
                "Koi... Mil Gaya", 2003, "Rohit Mehra",
                "A young man's encounter with an alien grants him "
                "extraordinary abilities.",
            ),
            (
                "Krrish", 2006, "Krishna / Krrish",
                "Rohit's son inherits his powers and becomes a masked "
                "superhero to save lives.",
            ),
            (
                "Krrish 3", 2013, "Krishna / Krrish",
                "Krrish must stop a genetically mutated villain and his "
                "army of mutants from destroying the city.",
            ),
        ],
    },

    # ------------------------------------------------------
    # DHOOM FRANCHISE
    # ------------------------------------------------------
    {
        "name": "Dhoom Franchise",
        "studio": "Yash Raj Films",
        "accent_color": "#7c2d12",
        "is_featured": False,
        "description": (
            "Yash Raj Films' high-speed heist franchise — cop Jai Dixit "
            "and sidekick Ali chase a different flamboyant master "
            "thief in each instalment."
        ),
        "titles": [
            (
                "Dhoom", 2004, "ACP Jai Dixit",
                "A police officer chases a gang of stylish bike-riding "
                "bank robbers.",
            ),
            (
                "Dhoom 2", 2006, "ACP Jai Dixit",
                "Jai and Ali pursue an elusive master thief across "
                "continents.",
            ),
            (
                "Dhoom 3", 2013, "ACP Jai Dixit",
                "The duo travel to Chicago to catch a circus performer "
                "moonlighting as a bank robber.",
            ),
        ],
    },

    # ------------------------------------------------------
    # GOLMAAL FRANCHISE
    # ------------------------------------------------------
    {
        "name": "Golmaal Franchise",
        "studio": "Rohit Shetty Picturez",
        "accent_color": "#ea580c",
        "is_featured": False,
        "description": (
            "Rohit Shetty's slapstick comedy franchise following a "
            "chaos-prone group of friends, led by Gopal, stumbling from "
            "one absurd misunderstanding to the next."
        ),
        "titles": [
            ("Golmaal: Fun Unlimited", 2006, "Gopal", ""),
            ("Golmaal Returns", 2008, "Gopal", ""),
            ("Golmaal 3", 2010, "Gopal", ""),
            ("Golmaal Again", 2017, "Gopal", ""),
        ],
    },

    # ------------------------------------------------------
    # HOUSEFULL FRANCHISE
    # ------------------------------------------------------
    {
        "name": "Housefull Franchise",
        "studio": "Nadiadwala Grandson Entertainment",
        "accent_color": "#c026d3",
        "is_featured": False,
        "description": (
            "Sajid Nadiadwala's ensemble comedy-of-errors franchise, "
            "packed with mistaken identities and slapstick chaos across "
            "a rotating star cast."
        ),
        "titles": [
            ("Housefull", 2010, "Ensemble", ""),
            ("Housefull 2", 2012, "Ensemble", ""),
            ("Housefull 3", 2016, "Ensemble", ""),
            ("Housefull 4", 2019, "Ensemble", ""),
            ("Housefull 5", 2025, "Ensemble", ""),
        ],
    },

    # ------------------------------------------------------
    # DABANGG FRANCHISE
    # ------------------------------------------------------
    {
        "name": "Dabangg Franchise",
        "studio": "Arbaaz Khan Productions",
        "accent_color": "#facc15",
        "is_featured": False,
        "description": (
            "Salman Khan's swaggering, mustache-twirling cop Chulbul "
            "Pandey takes on corrupt villains with equal parts brawn "
            "and one-liners."
        ),
        "titles": [
            ("Dabangg", 2010, "Chulbul Pandey", ""),
            ("Dabangg 2", 2012, "Chulbul Pandey", ""),
            ("Dabangg 3", 2019, "Chulbul Pandey", ""),
        ],
    },

    # ------------------------------------------------------
    # BAAGHI FRANCHISE
    # ------------------------------------------------------
    {
        "name": "Baaghi Franchise",
        "studio": "Nadiadwala Grandson Entertainment",
        "accent_color": "#be123c",
        "is_featured": False,
        "description": (
            "Tiger Shroff's high-octane martial-arts action franchise, "
            "built around rescue missions and elaborate stunt "
            "choreography."
        ),
        "titles": [
            ("Baaghi", 2016, "Ronny", ""),
            ("Baaghi 2", 2018, "Ranveer Pratap Singh", ""),
            ("Baaghi 3", 2020, "Ronnie", ""),
        ],
    },

    # ------------------------------------------------------
    # MUNNA BHAI SERIES
    # ------------------------------------------------------
    {
        "name": "Munna Bhai Series",
        "studio": "Vinod Chopra Films",
        "accent_color": "#059669",
        "is_featured": False,
        "description": (
            "Rajkumar Hirani's warm-hearted comedy franchise about a "
            "big-hearted Mumbai gangster, Munna Bhai, and his loyal "
            "sidekick Circuit."
        ),
        "titles": [
            (
                "Munna Bhai M.B.B.S.", 2003, "Munna Bhai",
                "A goon poses as a medical student to fulfil his father's "
                "wish, and ends up teaching the hospital a lesson in "
                "compassion.",
            ),
            (
                "Lage Raho Munna Bhai", 2006, "Munna Bhai",
                "Munna is haunted by the ghost of Mahatma Gandhi and "
                "starts preaching Gandhigiri to solve problems.",
            ),
        ],
    },

    # ------------------------------------------------------
    # RACE FRANCHISE
    # ------------------------------------------------------
    {
        "name": "Race Franchise",
        "studio": "Tips Industries",
        "accent_color": "#4338ca",
        "is_featured": False,
        "description": (
            "A glossy, twist-heavy thriller franchise of double-crosses, "
            "insurance scams and family betrayals, wrapped in high-end "
            "fashion and fast cars."
        ),
        "titles": [
            ("Race", 2008, "Ranvir Singh", ""),
            ("Race 2", 2013, "Ranvir Singh", ""),
            ("Race 3", 2018, "Shamsher Singh", ""),
        ],
    },

    # ------------------------------------------------------
    # BABY CINEMATIC UNIVERSE
    # ------------------------------------------------------
    {
        "name": "Baby Cinematic Universe",
        "studio": "Friday Filmworks / Cape of Good Films",
        "accent_color": "#0f172a",
        "is_featured": False,
        "description": (
            "Neeraj Pandey's espionage universe following an off-the-"
            "books Indian counter-terror unit, spanning field operative "
            "Ajay and desk analyst Shabana Khan."
        ),
        "titles": [
            (
                "Baby", 2015, "Ajay Singh Rajput",
                "A covert counter-terrorism unit races to stop a series "
                "of attacks on India.",
            ),
            (
                "Naam Shabana", 2017, "Shabana Khan",
                "A prequel following analyst Shabana Khan's recruitment "
                "into the same secret unit seen in Baby.",
            ),
        ],
    },

    # ------------------------------------------------------
    # BHOOL BHULAIYAA FRANCHISE
    # ------------------------------------------------------
    {
        "name": "Bhool Bhulaiyaa Franchise",
        "studio": "T-Series / Cine1 Studios",
        "accent_color": "#7e22ce",
        "is_featured": False,
        "description": (
            "A horror-comedy anthology of haunted havelis and "
            "reincarnation twists, unified by exorcist Rooh Baba across "
            "otherwise unconnected stories."
        ),
        "titles": [
            (
                "Bhool Bhulaiyaa", 2007, "Dr. Aditya Shrivastav",
                "A psychiatrist investigates a wife's supposed "
                "possession by a vengeful spirit in an old haveli.",
            ),
            (
                "Bhool Bhulaiyaa 2", 2022, "Ruhan 'Rooh Baba' Randhawa",
                "A con man posing as an exorcist gets pulled into a real "
                "haunted-mansion mystery.",
            ),
            (
                "Bhool Bhulaiyaa 3", 2024, "Ruhan 'Rooh Baba' Randhawa",
                "Rooh Baba returns for a new haunting with roots in a "
                "royal family's past.",
            ),
        ],
    },

    # ------------------------------------------------------
    # JOLLY LLB FRANCHISE
    # ------------------------------------------------------
    {
        "name": "Jolly LLB Franchise",
        "studio": "Star Studios / Fox Star Studios",
        "accent_color": "#166534",
        "is_featured": False,
        "description": (
            "Subhash Kapoor's courtroom satire franchise, following "
            "small-time lawyers named Jolly who take on corrupt systems "
            "one case at a time."
        ),
        "titles": [
            ("Jolly LLB", 2013, "Jagdish 'Jolly' Tyagi", ""),
            ("Jolly LLB 2", 2017, "Jagdishwar 'Jolly' Mishra", ""),
            ("Jolly LLB 3", 2025, "Jolly", ""),
        ],
    },

    # ------------------------------------------------------
    # DRISHYAM FRANCHISE
    # ------------------------------------------------------
    {
        "name": "Drishyam Franchise",
        "studio": "Panorama Studios / Aashirvad Cinemas",
        "accent_color": "#334155",
        "is_featured": False,
        "description": (
            "Jeethu Joseph's cat-and-mouse thriller about a father who "
            "outwits the police to protect his family after covering up "
            "a crime — remade across Indian languages and continued in "
            "a direct Hindi sequel series."
        ),
        "titles": [
            (
                "Drishyam", 2013, "Georgekutty",
                "A family man goes to extraordinary lengths to protect "
                "his family after covering up a crime.",
            ),
            (
                "Drishyam", 2015, "Vijay Salgaonkar",
                "The Hindi remake of the same cat-and-mouse thriller.",
            ),
            (
                "Drishyam 2", 2021, "Georgekutty",
                "Years later, new evidence threatens to unravel the "
                "family's carefully hidden secret.",
            ),
            (
                "Drishyam 2", 2022, "Vijay Salgaonkar",
                "The Hindi sequel, continuing directly from the first "
                "film's cover-up.",
            ),
        ],
    },

    # ------------------------------------------------------
    # SARKAR FRANCHISE
    # ------------------------------------------------------
    {
        "name": "Sarkar Franchise",
        "studio": "Varma Corporation",
        "accent_color": "#1c1917",
        "is_featured": False,
        "description": (
            "Ram Gopal Varma's Godfather-inspired saga of the Nagre "
            "family, Mumbai power brokers who dispense their own brand "
            "of underworld justice."
        ),
        "titles": [
            ("Sarkar", 2005, "Subhash Nagre", ""),
            ("Sarkar Raj", 2008, "Shankar Nagre", ""),
            ("Sarkar 3", 2017, "Subhash Nagre", ""),
        ],
    },

    # ------------------------------------------------------
    # KGF CINEMATIC UNIVERSE
    # ------------------------------------------------------

{
    "name": "KGF Cinematic Universe",
    "studio": "Hombale Films",
    "accent_color": "#92400e",
    "is_featured": True,
    "description": (
        "Prashanth Neel's brutal, larger-than-life underworld saga — "
        "Rocky's rise through the Kolar Gold Fields, tied directly "
        "into Salaar's own empire through a shared post-credits "
        "reveal."
    ),
    "titles": [
        (
            "KGF: Chapter 1", 2018, "Rocky",
            "A poor boy's rise to power in the brutal underworld of "
            "the Kolar Gold Fields.",
        ),
        (
            "KGF: Chapter 2", 2022, "Rocky",
            "Rocky's name strikes fear as he battles rivals and the "
            "government to keep his empire.",
        ),
        (
            "Salaar: Part 1 - Ceasefire", 2023, "Deva",
            "A gang leader's vow to a dying friend pulls him back "
            "into a brutal battle for a kingdom of crime.",
        ),
    ],
},

# ------------------------------------------------------
# PUSHPA FRANCHISE
# ------------------------------------------------------
{
    "name": "Pushpa Franchise",
    "studio": "Mythri Movie Makers",
    "accent_color": "#b45309",
    "is_featured": True,
    "description": (
        "Sukumar's red-sandalwood smuggling saga charting Pushpa "
        "Raj's rise from a lowly coolie to the most feared syndicate "
        "boss in the forest belt."
    ),
    "titles": [
        (
            "Pushpa: The Rise", 2021, "Pushpa Raj",
            "A labourer rises through the ranks of a red sandalwood "
            "smuggling syndicate.",
        ),
        (
            "Pushpa 2: The Rule", 2024, "Pushpa Raj",
            "Pushpa consolidates his empire as rivals and the law "
            "close in on him.",
        ),
    ],
},

# ------------------------------------------------------
# KRRISH UNIVERSE
# ------------------------------------------------------
{
    "name": "Krrish Universe",
    "studio": "Film Kraft Productions (Rakesh Roshan)",
    "accent_color": "#0284c7",
    "is_featured": False,
    "description": (
        "Rakesh Roshan's homegrown superhero saga — from an alien "
        "encounter that gifts a father superpowers, to his son "
        "Krishna becoming India's own masked superhero, Krrish."
    ),
    "titles": [
        (
            "Koi... Mil Gaya", 2003, "Rohit Mehra",
            "A young man's encounter with an alien grants him "
            "extraordinary abilities.",
        ),
        (
            "Krrish", 2006, "Krishna / Krrish",
            "Rohit's son inherits his powers and becomes a masked "
            "superhero to save lives.",
        ),
        (
            "Krrish 3", 2013, "Krishna / Krrish",
            "Krrish must stop a genetically mutated villain and his "
            "army of mutants from destroying the city.",
        ),
    ],
},

# ------------------------------------------------------
# DHOOM FRANCHISE
# ------------------------------------------------------
{
    "name": "Dhoom Franchise",
    "studio": "Yash Raj Films",
    "accent_color": "#7c2d12",
    "is_featured": False,
    "description": (
        "Yash Raj Films' high-speed heist franchise — cop Jai Dixit "
        "and sidekick Ali chase a different flamboyant master "
        "thief in each instalment."
    ),
    "titles": [
        (
            "Dhoom", 2004, "ACP Jai Dixit",
            "A police officer chases a gang of stylish bike-riding "
            "bank robbers.",
        ),
        (
            "Dhoom 2", 2006, "ACP Jai Dixit",
            "Jai and Ali pursue an elusive master thief across "
            "continents.",
        ),
        (
            "Dhoom 3", 2013, "ACP Jai Dixit",
            "The duo travel to Chicago to catch a circus performer "
            "moonlighting as a bank robber.",
        ),
    ],
},

# ------------------------------------------------------
# GOLMAAL FRANCHISE
# ------------------------------------------------------
{
    "name": "Golmaal Franchise",
    "studio": "Rohit Shetty Picturez",
    "accent_color": "#ea580c",
    "is_featured": False,
    "description": (
        "Rohit Shetty's slapstick comedy franchise following a "
        "chaos-prone group of friends, led by Gopal, stumbling from "
        "one absurd misunderstanding to the next."
    ),
    "titles": [
        ("Golmaal: Fun Unlimited", 2006, "Gopal", ""),
        ("Golmaal Returns", 2008, "Gopal", ""),
        ("Golmaal 3", 2010, "Gopal", ""),
        ("Golmaal Again", 2017, "Gopal", ""),
    ],
},

# ------------------------------------------------------
# HOUSEFULL FRANCHISE
# ------------------------------------------------------
{
    "name": "Housefull Franchise",
    "studio": "Nadiadwala Grandson Entertainment",
    "accent_color": "#c026d3",
    "is_featured": False,
    "description": (
        "Sajid Nadiadwala's ensemble comedy-of-errors franchise, "
        "packed with mistaken identities and slapstick chaos across "
        "a rotating star cast."
    ),
    "titles": [
        ("Housefull", 2010, "Ensemble", ""),
        ("Housefull 2", 2012, "Ensemble", ""),
        ("Housefull 3", 2016, "Ensemble", ""),
        ("Housefull 4", 2019, "Ensemble", ""),
        ("Housefull 5", 2025, "Ensemble", ""),
    ],
},

# ------------------------------------------------------
# DABANGG FRANCHISE
# ------------------------------------------------------
{
    "name": "Dabangg Franchise",
    "studio": "Arbaaz Khan Productions",
    "accent_color": "#facc15",
    "is_featured": False,
    "description": (
        "Salman Khan's swaggering, mustache-twirling cop Chulbul "
        "Pandey takes on corrupt villains with equal parts brawn "
        "and one-liners."
    ),
    "titles": [
        ("Dabangg", 2010, "Chulbul Pandey", ""),
        ("Dabangg 2", 2012, "Chulbul Pandey", ""),
        ("Dabangg 3", 2019, "Chulbul Pandey", ""),
    ],
},

# ------------------------------------------------------
# BAAGHI FRANCHISE
# ------------------------------------------------------
{
    "name": "Baaghi Franchise",
    "studio": "Nadiadwala Grandson Entertainment",
    "accent_color": "#be123c",
    "is_featured": False,
    "description": (
        "Tiger Shroff's high-octane martial-arts action franchise, "
        "built around rescue missions and elaborate stunt "
        "choreography."
    ),
    "titles": [
        ("Baaghi", 2016, "Ronny", ""),
        ("Baaghi 2", 2018, "Ranveer Pratap Singh", ""),
        ("Baaghi 3", 2020, "Ronnie", ""),
    ],
},

# ------------------------------------------------------
# MUNNA BHAI SERIES
# ------------------------------------------------------
{
    "name": "Munna Bhai Series",
    "studio": "Vinod Chopra Films",
    "accent_color": "#059669",
    "is_featured": False,
    "description": (
        "Rajkumar Hirani's warm-hearted comedy franchise about a "
        "big-hearted Mumbai gangster, Munna Bhai, and his loyal "
        "sidekick Circuit."
    ),
    "titles": [
        (
            "Munna Bhai M.B.B.S.", 2003, "Munna Bhai",
            "A goon poses as a medical student to fulfil his father's "
            "wish, and ends up teaching the hospital a lesson in "
            "compassion.",
        ),
        (
            "Lage Raho Munna Bhai", 2006, "Munna Bhai",
            "Munna is haunted by the ghost of Mahatma Gandhi and "
            "starts preaching Gandhigiri to solve problems.",
        ),
    ],
},

# ------------------------------------------------------
# RACE FRANCHISE
# ------------------------------------------------------
{
    "name": "Race Franchise",
    "studio": "Tips Industries",
    "accent_color": "#4338ca",
    "is_featured": False,
    "description": (
        "A glossy, twist-heavy thriller franchise of double-crosses, "
        "insurance scams and family betrayals, wrapped in high-end "
        "fashion and fast cars."
    ),
    "titles": [
        ("Race", 2008, "Ranvir Singh", ""),
        ("Race 2", 2013, "Ranvir Singh", ""),
        ("Race 3", 2018, "Shamsher Singh", ""),
    ],
},

# ------------------------------------------------------
# BABY CINEMATIC UNIVERSE
# ------------------------------------------------------
{
    "name": "Baby Cinematic Universe",
    "studio": "Friday Filmworks / Cape of Good Films",
    "accent_color": "#0f172a",
    "is_featured": False,
    "description": (
        "Neeraj Pandey's espionage universe following an off-the-"
        "books Indian counter-terror unit, spanning field operative "
        "Ajay and desk analyst Shabana Khan."
    ),
    "titles": [
        (
            "Baby", 2015, "Ajay Singh Rajput",
            "A covert counter-terrorism unit races to stop a series "
            "of attacks on India.",
        ),
        (
            "Naam Shabana", 2017, "Shabana Khan",
            "A prequel following analyst Shabana Khan's recruitment "
            "into the same secret unit seen in Baby.",
        ),
    ],
},

# ------------------------------------------------------
# BHOOL BHULAIYAA FRANCHISE
# ------------------------------------------------------
{
    "name": "Bhool Bhulaiyaa Franchise",
    "studio": "T-Series / Cine1 Studios",
    "accent_color": "#7e22ce",
    "is_featured": False,
    "description": (
        "A horror-comedy anthology of haunted havelis and "
        "reincarnation twists, unified by exorcist Rooh Baba across "
        "otherwise unconnected stories."
    ),
    "titles": [
        (
            "Bhool Bhulaiyaa", 2007, "Dr. Aditya Shrivastav",
            "A psychiatrist investigates a wife's supposed "
            "possession by a vengeful spirit in an old haveli.",
        ),
        (
            "Bhool Bhulaiyaa 2", 2022, "Ruhan 'Rooh Baba' Randhawa",
            "A con man posing as an exorcist gets pulled into a real "
            "haunted-mansion mystery.",
        ),
        (
            "Bhool Bhulaiyaa 3", 2024, "Ruhan 'Rooh Baba' Randhawa",
            "Rooh Baba returns for a new haunting with roots in a "
            "royal family's past.",
        ),
    ],
},

# ------------------------------------------------------
# JOLLY LLB FRANCHISE
# ------------------------------------------------------
{
    "name": "Jolly LLB Franchise",
    "studio": "Star Studios / Fox Star Studios",
    "accent_color": "#166534",
    "is_featured": False,
    "description": (
        "Subhash Kapoor's courtroom satire franchise, following "
        "small-time lawyers named Jolly who take on corrupt systems "
        "one case at a time."
    ),
    "titles": [
        ("Jolly LLB", 2013, "Jagdish 'Jolly' Tyagi", ""),
        ("Jolly LLB 2", 2017, "Jagdishwar 'Jolly' Mishra", ""),
        ("Jolly LLB 3", 2025, "Jolly", ""),
    ],
},

# ------------------------------------------------------
# DRISHYAM FRANCHISE
# ------------------------------------------------------
{
    "name": "Drishyam Franchise",
    "studio": "Panorama Studios / Aashirvad Cinemas",
    "accent_color": "#334155",
    "is_featured": False,
    "description": (
        "Jeethu Joseph's cat-and-mouse thriller about a father who "
        "outwits the police to protect his family after covering up "
        "a crime — remade across Indian languages and continued in "
        "a direct Hindi sequel series."
    ),
    "titles": [
        (
            "Drishyam", 2013, "Georgekutty",
            "A family man goes to extraordinary lengths to protect "
            "his family after covering up a crime.",
        ),
        (
            "Drishyam", 2015, "Vijay Salgaonkar",
            "The Hindi remake of the same cat-and-mouse thriller.",
        ),
        (
            "Drishyam 2", 2021, "Georgekutty",
            "Years later, new evidence threatens to unravel the "
            "family's carefully hidden secret.",
        ),
        (
            "Drishyam 2", 2022, "Vijay Salgaonkar",
            "The Hindi sequel, continuing directly from the first "
            "film's cover-up.",
        ),
    ],
},

# ------------------------------------------------------
# SARKAR FRANCHISE
# ------------------------------------------------------
{
    "name": "Sarkar Franchise",
    "studio": "Varma Corporation",
    "accent_color": "#1c1917",
    "is_featured": False,
    "description": (
        "Ram Gopal Varma's Godfather-inspired saga of the Nagre "
        "family, Mumbai power brokers who dispense their own brand "
        "of underworld justice."
    ),
    "titles": [
        ("Sarkar", 2005, "Subhash Nagre", ""),
        ("Sarkar Raj", 2008, "Shankar Nagre", ""),
        ("Sarkar 3", 2017, "Subhash Nagre", ""),
    ],
},

]