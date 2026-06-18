## Table Documentation — `film`

**Generated:** 2026-06-12 14:27:38

### Schema

| Column | Type | Nullable | Default |
|--------|------|----------|---------|
| `film_id` | integer | ✗ | — |
| `title` | character varying | ✓ | — |
| `description` | text | ✓ | — |
| `release_year` | integer | ✓ | — |
| `language_id` | smallint | ✓ | — |
| `original_language_id` | smallint | ✓ | — |
| `length` | smallint | ✓ | — |
| `rating` | USER-DEFINED | ✓ | — |
| `last_update` | timestamp without time zone | ✓ | — |
| `special_features` | ARRAY | ✓ | — |
| `fulltext` | tsvector | ✓ | — |

### Statistics

- **Row count:** 1,000
- **Table size:** 488 kB

### Sample Data

```json
[
  {
    "film_id": 1,
    "title": "ACADEMY DINOSAUR",
    "description": "A Epic Drama of a Feminist And a Mad Scientist who must Battle a Teacher in The Canadian Rockies",
    "release_year": 2006,
    "language_id": 1,
    "original_language_id": null,
    "length": 86,
    "rating": "PG",
    "last_update": "2007-09-10 17:46:03.905795",
    "special_features": [
      "Deleted Scenes",
      "Behind the Scenes"
    ],
    "fulltext": "'academi':1 'battl':15 'canadian':20 'dinosaur':2 'drama':5 'epic':4 'feminist':8 'mad':11 'must':14 'rocki':21 'scientist':12 'teacher':17"
  },
  {
    "film_id": 2,
    "title": "ACE GOLDFINGER",
    "description": "A Astounding Epistle of a Database Administrator And a Explorer who must Find a Car in Ancient China",
    "release_year": 2006,
    "language_id": 1,
    "original_language_id": null,
    "length": 48,
    "rating": "G",
    "last_update": "2007-09-10 17:46:03.905795",
    "special_features": [
      "Trailers",
      "Deleted Scenes"
    ],
    "fulltext": "'ace':1 'administr':9 'ancient':19 'astound':4 'car':17 'china':20 'databas':8 'epistl':5 'explor':12 'find':15 'goldfing':2 'must':14"
  },
  {
    "film_id": 3,
    "title": "ADAPTATION HOLES",
    "description": "A Astounding Reflection of a Lumberjack And a Car who must Sink a Lumberjack in A Baloon Factory",
    "release_year": 2006,
    "language_id": 1,
    "original_language_id": null,
    "length": 50,
    "rating": "NC-17",
    "last_update": "2007-09-10 17:46:03.905795",
    "special_features": [
      "Trailers",
      "Deleted Scenes"
    ],
    "fulltext": "'adapt':1 'astound':4 'baloon':19 'car':11 'factori':20 'hole':2 'lumberjack':8,16 'must':13 'reflect':5 'sink':14"
  },
  {
    "film_id": 4,
    "title": "AFFAIR PREJUDICE",
    "description": "A Fanciful Documentary of a Frisbee And a Lumberjack who must Chase a Monkey in A Shark Tank",
    "release_year": 2006,
    "language_id": 1,
    "original_language_id": null,
    "length": 117,
    "rating": "G",
    "last_update": "2007-09-10 17:46:03.905795",
    "special_features": [
      "Commentaries",
      "Behind the Scenes"
    ],
    "fulltext": "'affair':1 'chase':14 'documentari':5 'fanci':4 'frisbe':8 'lumberjack':11 'monkey':16 'must':13 'prejudic':2 'shark':19 'tank':20"
  },
  {
    "film_id": 5,
    "title": "AFRICAN EGG",
    "description": "A Fast-Paced Documentary of a Pastry Chef And a Dentist who must Pursue a Forensic Psychologist in The Gulf of Mexico",
    "release_year": 2006,
    "language_id": 1,
    "original_language_id": null,
    "length": 130,
    "rating": "G",
    "last_update": "2007-09-10 17:46:03.905795",
    "special_features": [
      "Deleted Scenes"
    ],
    "fulltext": "'african':1 'chef':11 'dentist':14 'documentari':7 'egg':2 'fast':5 'fast-pac':4 'forens':19 'gulf':23 'mexico':25 'must':16 'pace':6 'pastri':10 'psychologist':20 'pursu':17"
  }
]
```
