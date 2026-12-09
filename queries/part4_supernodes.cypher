// =====================================================================
// Run:
//   docker exec -i neo4j_movielens cypher-shell -u neo4j -p password123 < queries/part4_supernodes.cypher
// =====================================================================



// Top-10 nodes with the highest degree among all labels
MATCH (n)
WITH n, COUNT { (n)--() } AS degree
ORDER BY degree DESC
LIMIT 10
RETURN labels(n)[0] AS label,
       coalesce(n.name, n.title, toString(n.userId)) AS name,
       degree;


// 1.2. Statistical criterion: supernode = degree > mean + 3·σ within its label. Summary by labels...
MATCH (n)
WITH labels(n)[0] AS label, COUNT { (n)--() } AS degree
WITH label, avg(degree) AS mu, stDev(degree) AS sd, collect(degree) AS degrees
RETURN label,
       round(mu, 1)                               AS meanDegree,
       round(mu + 3 * sd)                         AS threshold,
       size([d IN degrees WHERE d > mu + 3 * sd]) AS supernodes,
       size(degrees)                              AS totalNodes
ORDER BY supernodes DESC;

// 1.3. Up to 3 supernodes (degree > mean + 3·σ within the label) with the highest degree for each label
MATCH (n)
WITH labels(n)[0] AS label, n, COUNT { (n)--() } AS degree
ORDER BY degree DESC
WITH label, avg(degree) AS mu, stDev(degree) AS sd,
     collect(coalesce(n.name, n.title, toString(n.userId)))[..3] AS names,
     collect(degree)[..3]                                       AS degrees
UNWIND range(0, size(names) - 1) AS i
WITH label, i, names[i] AS name, degrees[i] AS degree, mu + 3 * sd AS threshold
WHERE degree > threshold
RETURN label,
       i + 1              AS rank,
       name,
       degree,
       round(threshold)   AS threshold
ORDER BY label, rank;

// 2a. One hop: average rating of normal movie
PROFILE
MATCH (m:Movie {movieId: 1069})<-[r:RATED]-()
RETURN avg(r.rating);

// 2b. The same query for the supernode
PROFILE
MATCH (m:Movie {movieId: 2858})<-[r:RATED]-()
RETURN avg(r.rating);

// 2c. Two hops: all "other movies" of those who rated the normal movie
PROFILE
MATCH (m:Movie {movieId: 1069})<-[:RATED]-(:User)-[:RATED]->(other:Movie)
WHERE other <> m
RETURN count(other);

// 2d. The same for the supernode
PROFILE
MATCH (m:Movie {movieId: 2858})<-[:RATED]-(:User)-[:RATED]->(other:Movie)
WHERE other <> m
RETURN count(other);

// 2e. Smallest genre → ratings (Film-Noir, 44 movies)
PROFILE
MATCH (:Genre {name: 'Film-Noir'})<-[:HAS_GENRE]-(:Movie)<-[r:RATED]-()
RETURN count(r), avg(r.rating);

// 2f. Largest genre → ratings (Drama, 1 603 movies)
PROFILE
MATCH (:Genre {name: 'Drama'})<-[:HAS_GENRE]-(:Movie)<-[r:RATED]-()
RETURN count(r), avg(r.rating);
