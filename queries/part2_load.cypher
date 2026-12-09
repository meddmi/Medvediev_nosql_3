// =====================================================================
// Run:
//   docker exec -i neo4j_movielens cypher-shell -u neo4j -p password123 < queries/part2_load.cypher
// =====================================================================


CREATE CONSTRAINT user_id  IF NOT EXISTS FOR (u:User)  REQUIRE u.userId  IS UNIQUE;
CREATE CONSTRAINT movie_id IF NOT EXISTS FOR (m:Movie) REQUIRE m.movieId IS UNIQUE;
CREATE CONSTRAINT genre_nm IF NOT EXISTS FOR (g:Genre) REQUIRE g.name    IS UNIQUE;


// Load User nodes from users.csv
LOAD CSV WITH HEADERS FROM 'file:///users.csv' AS row
MERGE (u:User {userId: toInteger(row.userId)})
SET u.gender     = row.gender,
    u.age        = toInteger(row.age),
    u.occupation = toInteger(row.occupation);


// Load Movie nodes from movies.csv (title and year split out of the raw title)
LOAD CSV WITH HEADERS FROM 'file:///movies.csv' AS row
MERGE (m:Movie {movieId: toInteger(row.movieId)})
SET m.title = trim(substring(row.title, 0, size(row.title) - 6)),
    m.year  = toInteger(substring(row.title, size(row.title) - 5, 4));


// Load Genre nodes (distinct genres from movies.csv)
LOAD CSV WITH HEADERS FROM 'file:///movies.csv' AS row
UNWIND split(row.genres, '|') AS genreName
WITH DISTINCT genreName
MERGE (:Genre {name: genreName});


// Load HAS_GENRE relationships between movies and genres
LOAD CSV WITH HEADERS FROM 'file:///movies.csv' AS row
MATCH (m:Movie {movieId: toInteger(row.movieId)})
UNWIND split(row.genres, '|') AS genreName
MATCH (g:Genre {name: genreName})
MERGE (m)-[:HAS_GENRE]->(g);


CREATE INDEX movie_year   IF NOT EXISTS FOR (m:Movie) ON (m.year);
CREATE INDEX movie_title  IF NOT EXISTS FOR (m:Movie) ON (m.title);
CREATE INDEX rated_rating IF NOT EXISTS FOR ()-[r:RATED]-() ON (r.rating);


// Wait until all indexes are online
CALL db.awaitIndexes(300);


// Load RATED relationships from ratings.csv in batches of 10 000
CALL apoc.periodic.iterate(
  "LOAD CSV WITH HEADERS FROM 'file:///ratings.csv' AS row RETURN row",
  "MATCH (u:User  {userId:  toInteger(row.userId)})
   MATCH (m:Movie {movieId: toInteger(row.movieId)})
   MERGE (u)-[r:RATED]->(m)
   SET r.rating    = toInteger(row.rating),
       r.timestamp = toInteger(row.timestamp)",
  {batchSize: 10000, parallel: false}
) YIELD batches, total, timeTaken, committedOperations, failedOperations, errorMessages
RETURN batches, total, timeTaken, committedOperations, failedOperations, errorMessages;


// Check: number of users
MATCH (u:User)  RETURN count(u) AS users;

// Check: sample of 5 users
MATCH (u:User)
RETURN u.userId, u.gender, u.age, u.occupation
LIMIT 5;

// Check: number of movies
MATCH (m:Movie) RETURN count(m) AS movies;

// Check: number of genres
MATCH (g:Genre) RETURN count(g) AS genres;

// Check: number of ratings
MATCH ()-[r:RATED]->()     RETURN count(r) AS ratings;

// Check: number of movie-genre links
MATCH ()-[r:HAS_GENRE]->() RETURN count(r) AS movie_genres;
