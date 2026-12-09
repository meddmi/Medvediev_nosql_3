// =====================================================================
// Run:
//   docker exec -i neo4j_movielens cypher-shell -u neo4j -p password123 < queries/part3_requests.cypher
// =====================================================================

// ---------- Basic ----------

// Query 1. All Thriller movies with average rating above 4.0
MATCH (m:Movie)-[:HAS_GENRE]->(:Genre {name: 'Thriller'})
MATCH (:User)-[r:RATED]->(m)
WITH m, avg(r.rating) AS avgRating, count(r) AS ratingsCount
WHERE avgRating > 4.0
RETURN m.title AS title,
       m.year  AS year,
       round(avgRating, 2) AS avgRating,
       ratingsCount
ORDER BY avgRating DESC, ratingsCount DESC;


// Query 2. Users who have rated at least 50 movies with a rating of 5
MATCH (u:User)-[r:RATED {rating: 5}]->(:Movie)
WITH u, count(r) AS fiveStarCount
WHERE fiveStarCount > 50
RETURN u.userId AS userId,
       fiveStarCount
ORDER BY fiveStarCount DESC;


// ---------- Medium ----------

// Query 3. Movies rated by two specific users (user 1 and user 5) with a rating of 4 or higher
MATCH (u1:User {userId: 1})-[r1:RATED]->(m:Movie)<-[r2:RATED]-(u2:User {userId: 5})
WHERE r1.rating >= 4 AND r2.rating >= 4
RETURN m.title    AS title,
       m.year     AS year,
       r1.rating  AS user1Rating,
       r2.rating  AS user2Rating
ORDER BY title;


// Query 4. Genres whose movies get high ratings consistently (average rating and number of ratings)
MATCH (g:Genre)<-[:HAS_GENRE]-(:Movie)<-[r:RATED]-(:User)
WITH g, avg(r.rating) AS avgRating, count(r) AS ratingsCount, stDev(r.rating) AS ratingStdDev
RETURN g.name AS genre,
       round(avgRating, 3)    AS avgRating,
       ratingsCount,
       round(ratingStdDev, 2) AS ratingStdDev
ORDER BY avgRating DESC;


// ---------- Complex ----------

// Query 5. Recommendation "users with similar taste also watched" for userId=3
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


// Query 6. Shortest chain between two users (user 3 -> user 5, user 10 -> user 15) through common movies
UNWIND [[3, 5], [10, 15]] AS pair
MATCH (a:User {userId: pair[0]}), (b:User {userId: pair[1]})
MATCH p = shortestPath((a)-[:RATED*..6]-(b))
RETURN a.userId AS userA, 
       b.userId AS userB, 
       length(p) AS hops,
       [n IN nodes(p) | coalesce(n.title, 'user ' + toString(n.userId))] AS chain;