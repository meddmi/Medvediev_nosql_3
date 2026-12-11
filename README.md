# Medvediev_nosql_3 — MovieLens 1M in a Graph Database (Neo4j)

## Input Data

| File (after `convert.py`) | Fields | Rows |
|---|---|---|
| `import/users.csv`   | `userId, gender, age, occupation` | 6 040 |
| `import/movies.csv`  | `movieId, title, genres` | 3 883 |
| `import/ratings.csv` | `userId, movieId, rating, timestamp` | 1 000 209 |

Facts about the data that shaped the model:
- movies have **18 unique genres**, 6,408 movie–genre links in total;
- the year is always at the end of the title in the format `Title (1995)` — it should be extracted into a separate property;
- `age` in the dataset is not an age but an **age-group code** (1, 18, 25, 35, 45, 50, 56); `occupation` is an **occupation code** 0–20;
- `rating` is an integer 1–5; `timestamp` is in Unix seconds.

## Graph Schema

### Nodes

| Label | Properties | Key / constraint |
|---|---|---|
| `User`  | `userId: Integer`, `gender: String` ("M"/"F"), `age: Integer` (group code), `occupation: Integer` (code 0–20) | `userId` — UNIQUE |
| `Movie` | `movieId: Integer`, `title: String` (without year), `year: Integer` | `movieId` — UNIQUE |
| `Genre` | `name: String` | `name` — UNIQUE |

### Relationships

| Type | Direction | Properties | Count |
|---|---|---|---|
| `RATED`     | `(User)-[:RATED]->(Movie)`     | `rating: Integer` (1–5), `timestamp: Integer` (Unix) | 1 000 209 |
| `HAS_GENRE` | `(Movie)-[:HAS_GENRE]->(Genre)` | — | 6 408 |

### ASCII Diagram

```
  ╭────────────────────────────╮
  │        :User               │
  │────────────────────────────│
  │ userId     Integer (unique)│
  │ gender     String "M" | "F"│
  │ age        Integer         │
  │ occupation Integer         │
  ╰───────────┬────────────────╯
              │
              │ :RATED { rating: 1..5, timestamp: unix }  
              │ 
              ▼                       
  ╭──────────────────────────────╮
  │        :Movie                │
  │──────────────────────────────│
  │ movieId    Integer (unique)  │
  │ title      String            │
  │ year       Integer           │
  ╰───────────┬──────────────────╯
              │
              │ :HAS_GENRE
              │ 
              ▼
  ╭─────────────────────────────╮
  │        :Genre               │
  │─────────────────────────────│
  │ name       String (unique)  │
  ╰─────────────────────────────╯

```

![Scheme from Neo4j](screenshots/sheme.jpg)

### Indexes and Constraints

```cypher
CREATE CONSTRAINT user_id  IF NOT EXISTS FOR (u:User)  REQUIRE u.userId  IS UNIQUE;
CREATE CONSTRAINT movie_id IF NOT EXISTS FOR (m:Movie) REQUIRE m.movieId IS UNIQUE;
CREATE CONSTRAINT genre_nm IF NOT EXISTS FOR (g:Genre) REQUIRE g.name    IS UNIQUE;
```

Uniqueness constraints also provide the index needed for fast `MATCH`/`MERGE` by key while importing a million `RATED` relationships.

---

### 1. Which entities became nodes and which became relationships? Why?

Entities with their own identity and attributes became nodes: `User`, `Movie`, `Genre`. Facts about the connections between them became relationships: a rating (`RATED`) and a movie's membership in a genre (`HAS_GENRE`). Gender, age and occupation remain properties of `User`, because we only filter by them and never traverse the graph through them; the year is a `Movie` property for range filters.

### 2. Is a rating a `(User)-[:RATED]->(Movie)` relationship or a separate `(Rating)` node?

A `RATED {rating, timestamp}` relationship: a rating is just attributes of the connection, and in MovieLens 1M there is one rating per (user, movie) pair and nothing that needs to be "attached" to it. That is 1 hop and ~1 M records instead of ~3 M (a node + 2 relationships), so "who rated the same thing" queries and aggregations are simpler and faster. Trade-off: a relationship cannot be linked to other entities (reviews, likes) and is a poor fit for the history of rating changes — in that case a `Rating` node is needed, and the migration is mechanical.

### 3. Why is it better to store genres as `Genre` nodes rather than as a list property on `Movie`?

A genre is a shared entity (Drama has 1,603 movies), so a single node with `UNIQUE` on `name` eliminates duplication and spelling discrepancies. "All movies of genre X" is a traversal of relationships from one node, not a scan of all movies with `IN m.genres`. Queries such as "movies with shared genres", "a user's favorite genres" and per-genre aggregations become natural graph patterns. Downside: a genre node is a "supernode" with thousands of relationships, so queries going through it should be limited.

---

## Part 2. Data Loading (`queries/part2_load.cypher`)

All queries are in [`queries/part2_load.cypher`](queries/part2_load.cypher). To run:

```bash
docker exec -i neo4j_movielens cypher-shell -u neo4j -p password123 < queries/part2_load.cypher
```

The script is idempotent: `MERGE` is used everywhere, so re-running it creates no duplicates (verified — the counts are the same after a second run).

### Loading Nodes

**0. Uniqueness constraints.** `CREATE CONSTRAINT ... IS UNIQUE` for `User.userId`, `Movie.movieId`, `Genre.name`. They are created *before* loading: `MERGE` without an index on the key scans all nodes for every row, whereas constraints provide both an index and a uniqueness guarantee.

**1. Users.**
```cypher
LOAD CSV WITH HEADERS FROM 'file:///users.csv' AS row
MERGE (u:User {userId: toInteger(row.userId)})
SET u.gender = row.gender, u.age = toInteger(row.age), u.occupation = toInteger(row.occupation);
```
`LOAD CSV` reads values as strings, so numbers are explicitly converted to `Integer`. `MERGE` contains only the `userId` key and the rest goes in `SET`: if all properties were listed in `MERGE`, then changing any of them before a re-run would create a duplicate instead of an update.

**2. Movies.**
```cypher
MERGE (m:Movie {movieId: toInteger(row.movieId)})
SET m.title = trim(substring(row.title, 0, size(row.title) - 6)),
    m.year  = toInteger(substring(row.title, size(row.title) - 5, 4));
```
All titles have the format `Title (YYYY)`, so the year is the 4 characters before the final `)`, and the title is everything up to the space before the parenthesis (the last 6 characters are dropped). This yields the schema from part 1 (`title` without the year + `year`) without any external CSV processing.

**3. Genres.** `UNWIND split(row.genres, '|')` expands the string `Animation|Children's|Comedy` into three rows; `WITH DISTINCT` keeps the unique names, and `MERGE` creates 18 `Genre` nodes.

**4. `HAS_GENRE` relationships.** For each movie we split the genres again, find the nodes via `MATCH` (they already exist) and create `MERGE (m)-[:HAS_GENRE]->(g)`. There are only 6,408 relationships, so a single transaction without batching is enough.

### Indexes

Indexes on `userId`, `movieId` and `name` have already been created by the constraints from step 0 — they are what speed up `MATCH` when loading relationships. In addition, the following are created:

```cypher
CREATE INDEX movie_year   IF NOT EXISTS FOR (m:Movie) ON (m.year);
CREATE INDEX movie_title  IF NOT EXISTS FOR (m:Movie) ON (m.title);
CREATE INDEX rated_rating IF NOT EXISTS FOR ()-[r:RATED]-() ON (r.rating);
CALL db.awaitIndexes(300);
```
`year` and `title` are for filters like `year >= 1990` and lookups by title; `rated_rating` is a relationship property index for queries such as `WHERE r.rating >= 4`. `db.awaitIndexes` waits until the indexes are `ONLINE`, so that subsequent queries already use them.

### Loading `RATED` Relationships

```cypher
CALL apoc.periodic.iterate(
  "LOAD CSV WITH HEADERS FROM 'file:///ratings.csv' AS row RETURN row",
  "MATCH (u:User  {userId:  toInteger(row.userId)})
   MATCH (m:Movie {movieId: toInteger(row.movieId)})
   MERGE (u)-[r:RATED]->(m)
   SET r.rating = toInteger(row.rating), r.timestamp = toInteger(row.timestamp)",
  {batchSize: 10000, parallel: false});
```
- **Why `apoc.periodic.iterate`.** A million relationships in one transaction runs into memory limits and timeouts. The first query (the source) streams the CSV rows; the second (the action) runs in batches of 10,000 rows, each batch being a separate transaction (101 batches in total).
- **`MATCH` for nodes, `MERGE` only for the relationship.** The nodes already exist, so `MATCH` on indexed keys is fast and cannot accidentally create a stray node. `MERGE (u)-[r:RATED]->(m)` has no properties, while `rating`/`timestamp` go in `SET`, following the same logic as for nodes: a re-run updates the relationship instead of duplicating it.
- **Why `parallel: false`.** Parallel threads write relationships to the same nodes (one user has hundreds of ratings) and compete for locks, which leads to deadlocks and retries. Sequential loading is reliable, and for 1 M relationships it takes only ~20 seconds anyway. `parallel: true` is safe only when threads do not touch shared nodes, which is not the case here.
- Result (`failedOperations = 0`): `batches = 101, total = 1000209, committedOperations = 1000209`.

### Verification

![Part 2 — loading ratings and verifying counts](screenshots/02.jpg)


---

## Part 3. Analytical Queries (`queries/part3_requests.cypher`)

All queries are in [`queries/part3_requests.cypher`](queries/part3_requests.cypher). To run:

```bash
docker exec -i neo4j_movielens cypher-shell -u neo4j -p password123 < queries/part3_requests.cypher
```

### Basic Queries

#### Query 1. Thriller movies with an average rating > 4.0

```cypher
MATCH (m:Movie)-[:HAS_GENRE]->(:Genre {name: 'Thriller'})
MATCH (:User)-[r:RATED]->(m)
WITH m, avg(r.rating) AS avgRating, count(r) AS ratingsCount
WHERE avgRating > 4.0
RETURN m.title AS title,
       m.year  AS year,
       round(avgRating, 2) AS avgRating,
       ratingsCount
ORDER BY avgRating DESC, ratingsCount DESC;
```

![Query 1 — result](screenshots/03-1.jpg)

**Why this way.**
- The traversal starts from the `Genre {name: 'Thriller'}` node (a lookup via the unique index) rather than from a scan of all movies — this is the benefit of genre nodes from part 1.
- The second `MATCH` goes from the movies found to their ratings, so only the necessary `RATED` relationships are counted.
- The `avgRating > 4.0` filter is in the `WHERE` after `WITH`, because a condition on an aggregate cannot be placed in a `WHERE` before aggregation — Cypher has no separate `HAVING`; `WITH ... WHERE` plays that role.
- `count(r)` is added to the output to show how reliable the average is (for *The Spiral Staircase* it is only 43 ratings, for *The Usual Suspects* — 1,783). The task does not require a minimum number of ratings, so I did not introduce one.

#### Query 2. Users who gave a 5 to more than 50 movies

```cypher
MATCH (u:User)-[r:RATED {rating: 5}]->(:Movie)
WITH u, count(r) AS fiveStarCount
WHERE fiveStarCount > 50
RETURN u.userId AS userId,
       fiveStarCount
ORDER BY fiveStarCount DESC;
```

![Query 2 — result](screenshots/03-2.jpg)

**Why this way.**
- The condition `rating = 5` is written as a property in the relationship pattern `[r:RATED {rating: 5}]`, so Neo4j can use the `rated_rating` index created in part 2 and avoid reading all million relationships.
- Grouping by `u` happens implicitly: the `WITH` contains the node `u` and the aggregate `count(r)`.
- The threshold "more than 50" is a strict `>`, as in the task statement (exactly 50 does not qualify).

### Intermediate Queries

#### Query 3. Movies that both userId=1 and userId=5 rated ≥ 4

```cypher
MATCH (u1:User {userId: 1})-[r1:RATED]->(m:Movie)<-[r2:RATED]-(u2:User {userId: 5})
WHERE r1.rating >= 4 AND r2.rating >= 4
RETURN m.title    AS title,
       m.year     AS year,
       r1.rating  AS user1Rating,
       r2.rating  AS user2Rating
ORDER BY title;
```

![Query 3 — result](screenshots/03-3.jpg)


**What it does.** Finds movies that have `RATED` relationships from both users at once, and keeps those where both ratings are ≥ 4 (there are 4 such movies).

**Why this way.**
- This is a single "User → Movie ← User" pattern: the shared movie `m` is the intersection point of two relationships, so neither a `JOIN` nor a list intersection is needed.
- Both users are looked up by the unique `userId`, so the traversal starts from two nodes and touches only their ratings (53 and 198 relationships).
- Both ratings are returned as separate columns to show that each is indeed ≥ 4. Two relationship variables (`r1`, `r2`) are needed because each relationship has its own `rating`.

#### Query 4. Genres with consistently high ratings

```cypher
MATCH (g:Genre)<-[:HAS_GENRE]-(:Movie)<-[r:RATED]-(:User)
WITH g, avg(r.rating) AS avgRating, count(r) AS ratingsCount, stDev(r.rating) AS ratingStdDev
RETURN g.name AS genre,
       round(avgRating, 3)    AS avgRating,
       ratingsCount,
       round(ratingStdDev, 2) AS ratingStdDev
ORDER BY avgRating DESC;
```

![Query 4 — result](screenshots/03-4.jpg)

**Why this way.**
- The pattern traverses the whole `Genre ← Movie ← User` chain and aggregates by genre: each rating counts toward all genres of its movie (a movie may have several genres), which is what "genre ratings" requires.
- Besides the average and the count, `stDev` is output: "consistently high" means not only a high average but also a small spread. The smallest deviation (0.93) belongs to Film-Noir, i.e. it is both the highest and the most consistent; Horror is the lowest and the most polarized (σ = 1.23).
- `ratingsCount` shows the weight of the average: Drama (354 K ratings) and Documentary (7.9 K) have similar averages, but the reliability of those averages differs.

### Advanced Queries

#### Query 5. Recommendations "users with similar tastes also watched" (for userId = 3)

```cypher
MATCH (me:User {userId: 3})-[r1:RATED]->(:Movie)<-[r2:RATED]-(peer:User)
WHERE r1.rating >= 4 AND r2.rating >= 4 AND peer <> me
WITH me, peer, count(*) AS commonLiked
WHERE commonLiked >= 5
WITH me, peer, commonLiked
ORDER BY commonLiked DESC
LIMIT 50
MATCH (peer)-[r:RATED]->(rec:Movie)
WHERE r.rating >= 4
  AND NOT (me)-[:RATED]->(rec)
WITH rec,
     count(peer)       AS peers,
     sum(commonLiked)  AS score,
     avg(r.rating)     AS avgPeerRating
WHERE peers >= 3
RETURN rec.title AS title,
       rec.year  AS year,
       peers,
       score,
       round(avgPeerRating, 2) AS avgPeerRating
ORDER BY score DESC, avgPeerRating DESC
LIMIT 10;
```

![Query 5 — result](screenshots/03-5.jpg)


**What it does.** This is collaborative filtering in three steps:
1. **Similar users.** "Taste similarity" = the number of movies that both user 3 and another user rated ≥ 4 (`commonLiked`). Those with at least 5 such overlaps are kept, and the top 50 by overlap are taken.
2. **Candidates.** From the movies these 50 users rated ≥ 4, those already rated by user 3 are discarded (`NOT (me)-[:RATED]->(rec)`).
3. **Ranking.** For each candidate, `peers` is how many "neighbors" approved it, `score` is the sum of their `commonLiked` (a close neighbor's vote weighs more), and `avgPeerRating` is their average rating.

**Why this way.**
- The thresholds `commonLiked >= 5` and `LIMIT 50` are needed for quality and speed: user 3 has 5,554 co-raters (at least one shared movie rated ≥ 4), but only 2,934 of them have ≥ 5 such overlaps; one or two overlaps are more likely coincidence than similar taste. Limiting to the top 50 also makes the second step cheap: the ratings of only 50 users are read instead of those of thousands.
- `WITH me, peer, commonLiked ORDER BY ... LIMIT 50` is placed in a separate `WITH`, because in Cypher `ORDER BY`/`LIMIT` cannot follow the `WHERE` of the same `WITH`.
- `NOT (me)-[:RATED]->(rec)` is a pattern predicate: the "not watched yet" requirement is implemented as the absence of a relationship, without a separate list of watched movies.
- `peers >= 3` filters out incidental movies liked by only one or two neighbors.
- Sorting by `score` rather than just `peers` favors movies approved by the users with the closest taste.
- The `>= 4` filter in both steps means "liked"; requiring only fives would be too strict: user 3 has only 51 ratings, 37 of which are 4 or higher.

#### Query 6. Shortest chain between two users through shared movies

```cypher
UNWIND [[3, 5], [10, 15]] AS pair
MATCH (a:User {userId: pair[0]}), (b:User {userId: pair[1]})
MATCH p = shortestPath((a)-[:RATED*..6]-(b))
RETURN a.userId AS userA, 
       b.userId AS userB, 
       length(p) AS hops,
       [n IN nodes(p) | coalesce(n.title, 'user ' + toString(n.userId))] AS chain;
```

![Query 6 — result](screenshots/03-6.jpg)

**Why this way.**
- The path is specified **without direction** `-[:RATED*..6]-`: `RATED` relationships go from a user to a movie, so to traverse User → Movie → User the second relationship has to be followed against its arrow. With a direction, no path between two users would exist at all.
- `shortestPath` performs a bidirectional breadth-first search (BFS) from both ends, so it is fast even on a million relationships. The upper bound `..6` protects against an endless search if no connection exists.
- A length filter must not be placed in a `WHERE` directly after `shortestPath` — Neo4j then falls back to exhaustive search and the query does not finish in a reasonable time (verified). So if filtering by length is needed, it is done in a subsequent `WITH`.
- `coalesce(n.title, 'user ' + toString(n.userId))` makes the chain readable: movies are shown by title, users as `user <id>`.
- Result: users 3 and 5 are connected through *Men in Black*, and 10 and 15 through *Superman*; in both cases the path has 2 hops.

### Answers to Questions

#### What does path length mean in this context?

Path length is the number of `RATED` relationships that must be traversed. One hop is one step along a `RATED` relationship: from a user to a movie or from a movie to a user. The graph is bipartite (`RATED` relationships connect only `User` and `Movie`), so a path between two users always alternates `User → Movie → User → …` and has an **even** length. A path of length 2 means that two users rated the same movie.

#### How to interpret a path of length 4? Of length 6?

Length 4 (`A → movie → C → movie → B`) means that A and B have not rated any movie in common, but are linked by an intermediary C who rated one movie in common with each of them — a "friend of a friend" by taste (example: 1 → *Dead Poets Society* → 303 → *Men in Black* → 2133). Length 6 means two intermediate users and three movies, i.e. a "friend of a friend of a friend": the connection is weak, and A's and B's tastes overlap only indirectly.

---

## Part 4. Supernode Detection (`queries/part4_supernodes.cypher`)

All queries are in [`queries/part4_supernodes.cypher`](queries/part4_supernodes.cypher). To run:

```bash
docker exec -i neo4j_movielens cypher-shell -u neo4j -p password123 < queries/part4_supernodes.cypher
```

A **supernode** is a node with an anomalously large number of relationships compared with the other nodes of the same type. The measure is the **degree**: the number of relationships attached to a node in either direction. All queries are read-only.

![Part 4, step 1 — results of queries 1.1–1.3: top nodes, the statistical criterion and the largest supernodes per label](screenshots/04-supernodes.jpg)

### Step 1. Finding nodes with an anomalously large number of relationships

#### 1.1. Top 10 nodes by degree

**What it does.** For every node (of any label) it counts the relationships and returns the 10 largest. All 10 are movies; the leader is *American Beauty* (3,430 relationships), followed by *Star Wars: Episode IV* and *V* (2,995 each), *Return of the Jedi* (2,888) and *Jurassic Park* (2,675).

**Why this way.**
- `COUNT { (n)--() }` is a counting subquery from Neo4j 5: the undirected pattern `--` counts both incoming and outgoing relationships, and to count them Neo4j does not walk the neighbors but takes a ready-made number from the store — which is fast even for all 9,941 nodes.
- The query is not bound to a label (`MATCH (n)`), because it is not known in advance where to look for supernodes: this is the "reconnaissance" step.
- `coalesce(n.name, n.title, toString(n.userId))` gives one readable column for three labels whose identifier lives in different properties.
- A movie's degree also includes its `HAS_GENRE` relationships (for *American Beauty* that is 3,428 ratings + 2 genres).

#### 1.2. Statistical criterion: degree > mean + 3σ within a label

**What it does.** Treats as supernodes those nodes whose degree exceeds the mean of their label by more than three standard deviations, and counts them per label: 228 in total (143 + 84 + 1).

**Why this way.**
- The threshold is not picked arbitrarily (like "> 1000") but computed from each label's own distribution, so the method is portable to other data.
- `collect(degree)` makes it possible to compute both the threshold and the number of violators in one pass, without rescanning.
- The 3σ criterion is a heuristic: with a long tail σ itself is inflated by the tail, so the threshold is lenient.

#### 1.3. The largest supernodes of each label

**What it does.** For each label it takes up to three nodes with the highest degree and keeps only those exceeding that label's μ + 3σ threshold (the criterion from 1.2), so there are 0 to 3 rows per label. Result: three nodes each for Movie and User; for Genre only *Drama* (1,603 against a threshold of 1,597, barely above), while *Comedy* (1,200) does not reach the threshold. These are the seven largest representatives out of 228 supernodes.

### Step 2. Query cost: supernode vs. regular node

Queries 2a–2f in the file are run with `PROFILE`: it returns `DbHits` — the number of storage accesses, i.e. a measure of work independent of the cache and machine load.

![Part 4, step 2 — PROFILE of queries 2a–2d](screenshots/04-compare1.jpg)

![Part 4, step 2 — PROFILE of queries 2d–2f](screenshots/04-compare2.jpg)

(Timings are taken from a repeated run with a warm cache; the first run is slower. Exact milliseconds depend on the machine, so DbHits are the better basis for comparison.)

### Answers to Questions

#### 1. Which nodes turned out to be supernodes? How many relationships do they have?

By the criterion "degree > μ + 3σ within a label", the supernodes are 84 movies out of 3,883 (threshold 1,398 relationships), 143 users out of 6,040 (threshold 744) and one genre — *Drama*. The largest movies are *American Beauty* (3,430 relationships) and *Star Wars: Episode IV* and *V* (2,995 each); the largest user is `4169` (2,314); *Drama* has 1,603 relationships against a threshold of 1,597, so it is a borderline case (with 18 nodes the σ estimate is unreliable). For comparison, the median movie has 111 relationships and the median user has 96. These are moderate supernodes: in social networks they have millions of relationships, so here they are rather hubs that show up in multi-hop traversals.

#### 2. Why is a query touching such a node slower than one on a "regular" node with the same indexes?

The index only helps find the starting node (which costs the same for any movie); the entire difference arises during relationship expansion, whose cost is linear in the degree. One hop through *American Beauty* costs 6,861 db hits versus 225 for a regular movie (≈ 30×), with a degree ratio of ≈ 31×. At two hops the cost multiplies, because each of the 3,428 users leads on to their own ratings: 1.44 M db hits versus 86,613 (≈ 17×) and ≈ 100 ms versus ≈ 7 ms. Moreover, users who rated a popular movie are themselves the most active, so the traversal also touches other large nodes, and aggregation (`avg`, `count`) forces reading all relationships without early pruning.

#### 3. What strategy should be applied to this dataset? Are genre nodes supernodes too?

Genres are barely supernodes by degree (at most 1,603 relationships in *Drama*), and a direct "genre → its movies" traversal is cheap — a few thousand db hits. The problem appears when one goes through a genre to the ratings: *Drama* → movies → ratings is 354,529 `RATED` relationships and 716,671 db hits (≈ 120 ms) versus 36,741 (≈ 7 ms) for *Film-Noir*, so a genre is a "gateway" to supernode movies. The recommended strategy is denormalization: the MovieLens 1M dataset is static, so the aggregates should be computed once and stored on the `Movie` and `Genre` nodes:

```cypher
MATCH (m:Movie)<-[r:RATED]-()
WITH m, count(r) AS cnt, avg(r.rating) AS avg
SET m.ratingsCount = cnt, m.avgRating = avg;
```

Then query 1 reads the 492 *Thriller* movies instead of 189,680 `RATED` relationships, and query 4 (with the aggregate stored on the `Genre` node) reads only 18 nodes. For new ratings, the counters are updated incrementally or by a periodic recalculation.

---

## Analysis and Conclusions

### 1. Graph vs SQL: what is hard or impossible to write in SQL

The hardest queries to write in SQL are those where the depth of the connection is not known in advance — the shortest path between two users, reachability, connected components: without recursive queries they are impossible, and with them they are cumbersome and slow. Even for a fixed number of hops the graph is more readable: each new hop is just another fragment of the pattern rather than another `JOIN` with its own aliases and conditions.

### 2. Where the graph loses: when the relational model fits better

The graph loses where **all** records need to be aggregated or filtered, rather than following relationships from a few starting nodes: reports and groupings over all ratings (averages per genre, distributions, top-N) are handled more naturally and faster by the tabular model. The relational model is also better for export and BI tools, bulk loading, and integrity control (types, `CHECK`, foreign keys), which Neo4j Community has almost none of.

### 3. Schema improvements that would speed up the part 3 queries

Queries 1, 2 and 4 recompute an aggregate over hundreds of thousands of `RATED` relationships every time, and the ratings in the dataset do not change, so it makes sense to store precomputed `ratingsCount` and `avgRating` on `Movie` and `Genre` nodes, and the number of fives on `User` (with an index). For query 5, it helps to materialize the users with the closest taste as `(:User)-[:SIMILAR_TO]->(:User)` relationships and to move the "not watched yet" check after the aggregation; queries 3 and 6 already start from an index and need nothing.

