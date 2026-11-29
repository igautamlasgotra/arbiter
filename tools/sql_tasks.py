"""Text-to-SQL tasks for the SQL family, written against the Chinook database.

Why these and not Spider itself. The synopsis named Spider, and Spider's
questions are published -- but its *databases* are not distributed with the
question files. They ship as a a multi-hundred-megabyte archive behind a Google
Drive link, which cannot be fetched by a script and cannot be committed, so a
Spider-based SQL family would not have been reproducible by anyone reading the
report. The questions below are therefore written by us against Chinook, a
small MIT-licensed sample database that downloads deterministically, and each
one is graded by Spider's own published hardness rubric (Yu et al., 2018) rather
than by our impression of how hard it looks. The deviation and its reason are
recorded in the report.

Every gold query is executed when the benchmark is built. A query that errors,
returns no rows, or returns a different result on a second execution is
rejected, so no task can enter the benchmark with an unverifiable answer.

`source_id` is stable: it is what the sampler sorts on, so renaming a task
would reshuffle the benchmark. Do not renumber these.
"""

from __future__ import annotations

SQL_TASKS: list[dict[str, str]] = [
    # ---------------------------------------------------------------- simple
    {
        "source_id": "chinook/001",
        "question": "List the names of all genres in the database.",
        "gold_sql": "SELECT Name FROM Genre",
    },
    {
        "source_id": "chinook/002",
        "question": "How many tracks are stored in the database?",
        "gold_sql": "SELECT COUNT(*) FROM Track",
    },
    {
        "source_id": "chinook/003",
        "question": "Give the first and last names of every customer who lives in Brazil.",
        "gold_sql": "SELECT FirstName, LastName FROM Customer WHERE Country = 'Brazil'",
    },
    {
        "source_id": "chinook/004",
        "question": "What is the total amount of the single largest invoice?",
        "gold_sql": "SELECT MAX(Total) FROM Invoice",
    },
    {
        "source_id": "chinook/005",
        "question": "List the distinct billing countries that appear on invoices.",
        "gold_sql": "SELECT DISTINCT BillingCountry FROM Invoice",
    },
    {
        "source_id": "chinook/006",
        "question": "List the names of all media types.",
        "gold_sql": "SELECT Name FROM MediaType",
    },
    {
        "source_id": "chinook/007",
        "question": "What is the average length of a track, in milliseconds?",
        "gold_sql": "SELECT AVG(Milliseconds) FROM Track",
    },
    {
        "source_id": "chinook/008",
        "question": "List the names of all playlists in alphabetical order.",
        "gold_sql": "SELECT Name FROM Playlist ORDER BY Name",
    },
    {
        "source_id": "chinook/009",
        "question": "How many customers are based in the USA?",
        "gold_sql": "SELECT COUNT(*) FROM Customer WHERE Country = 'USA'",
    },
    {
        "source_id": "chinook/010",
        "question": "What is the duration in milliseconds of the longest track?",
        "gold_sql": "SELECT MAX(Milliseconds) FROM Track",
    },
    {
        "source_id": "chinook/011",
        "question": "List the email addresses of customers who have no company recorded.",
        "gold_sql": "SELECT Email FROM Customer WHERE Company IS NULL",
    },
    {
        "source_id": "chinook/012",
        "question": "How many invoices were billed to a city in Germany?",
        "gold_sql": "SELECT COUNT(*) FROM Invoice WHERE BillingCountry = 'Germany'",
    },
    # ---------------------------------------------------------------- joins,
    # grouping and ordering
    {
        "source_id": "chinook/013",
        "question": (
            "For each genre, give the genre name and the number of tracks that "
            "belong to it."
        ),
        "gold_sql": (
            "SELECT g.Name, COUNT(t.TrackId) FROM Genre g "
            "JOIN Track t ON t.GenreId = g.GenreId GROUP BY g.GenreId, g.Name"
        ),
    },
    {
        "source_id": "chinook/014",
        "question": "List the names of the tracks on the album titled 'Let There Be Rock'.",
        "gold_sql": (
            "SELECT t.Name FROM Track t JOIN Album a ON t.AlbumId = a.AlbumId "
            "WHERE a.Title = 'Let There Be Rock'"
        ),
    },
    {
        "source_id": "chinook/015",
        "question": (
            "Which five customers have spent the most in total? Give their first "
            "name, last name and total spent, highest first."
        ),
        "gold_sql": (
            "SELECT c.FirstName, c.LastName, SUM(i.Total) AS spent FROM Customer c "
            "JOIN Invoice i ON i.CustomerId = c.CustomerId "
            "GROUP BY c.CustomerId, c.FirstName, c.LastName "
            "ORDER BY spent DESC, c.CustomerId LIMIT 5"
        ),
    },
    {
        "source_id": "chinook/016",
        "question": (
            "For each country, give the country and the number of customers based "
            "there, most customers first."
        ),
        "gold_sql": (
            "SELECT Country, COUNT(*) AS n FROM Customer "
            "GROUP BY Country ORDER BY n DESC, Country"
        ),
    },
    {
        "source_id": "chinook/017",
        "question": "Give the names of artists who have more than five albums.",
        "gold_sql": (
            "SELECT ar.Name FROM Artist ar JOIN Album al ON al.ArtistId = ar.ArtistId "
            "GROUP BY ar.ArtistId, ar.Name HAVING COUNT(al.AlbumId) > 5"
        ),
    },
    {
        "source_id": "chinook/018",
        "question": (
            "Give the total invoiced amount per billing country, largest total first."
        ),
        "gold_sql": (
            "SELECT BillingCountry, SUM(Total) AS revenue FROM Invoice "
            "GROUP BY BillingCountry ORDER BY revenue DESC, BillingCountry"
        ),
    },
    {
        "source_id": "chinook/019",
        "question": (
            "For each employee who supports customers, give their first name, last "
            "name and the number of customers they support."
        ),
        "gold_sql": (
            "SELECT e.FirstName, e.LastName, COUNT(c.CustomerId) AS n FROM Employee e "
            "JOIN Customer c ON c.SupportRepId = e.EmployeeId "
            "GROUP BY e.EmployeeId, e.FirstName, e.LastName"
        ),
    },
    {
        "source_id": "chinook/020",
        "question": (
            "List the album title and the artist name for every album whose title "
            "contains the word 'Live'."
        ),
        "gold_sql": (
            "SELECT al.Title, ar.Name FROM Album al "
            "JOIN Artist ar ON ar.ArtistId = al.ArtistId "
            "WHERE al.Title LIKE '%Live%'"
        ),
    },
    {
        "source_id": "chinook/021",
        "question": (
            "Give the five countries with the highest average invoice total, "
            "reporting the country and that average, highest first."
        ),
        "gold_sql": (
            "SELECT BillingCountry, AVG(Total) AS avg_total FROM Invoice "
            "GROUP BY BillingCountry ORDER BY avg_total DESC, BillingCountry LIMIT 5"
        ),
    },
    {
        "source_id": "chinook/022",
        "question": (
            "Give the name and genre name of every track longer than fifteen minutes."
        ),
        "gold_sql": (
            "SELECT t.Name, g.Name FROM Track t JOIN Genre g ON g.GenreId = t.GenreId "
            "WHERE t.Milliseconds > 900000"
        ),
    },
    {
        "source_id": "chinook/023",
        "question": (
            "Which media types have more than two hundred tracks? Give the media "
            "type name and the track count."
        ),
        "gold_sql": (
            "SELECT m.Name, COUNT(t.TrackId) AS n FROM MediaType m "
            "JOIN Track t ON t.MediaTypeId = m.MediaTypeId "
            "GROUP BY m.MediaTypeId, m.Name HAVING COUNT(t.TrackId) > 200"
        ),
    },
    # ---------------------------------------------------------------- multi-join,
    # nesting and set logic
    {
        "source_id": "chinook/024",
        "question": (
            "For each genre, give the genre name and the total revenue its tracks "
            "generated, counting only genres with more than one hundred in revenue, "
            "largest revenue first."
        ),
        "gold_sql": (
            "SELECT g.Name, SUM(il.UnitPrice * il.Quantity) AS revenue FROM Genre g "
            "JOIN Track t ON t.GenreId = g.GenreId "
            "JOIN InvoiceLine il ON il.TrackId = t.TrackId "
            "GROUP BY g.GenreId, g.Name "
            "HAVING SUM(il.UnitPrice * il.Quantity) > 100 "
            "ORDER BY revenue DESC, g.Name"
        ),
    },
    {
        "source_id": "chinook/025",
        "question": (
            "Which three artists sold the most track units? Give the artist name and "
            "the number of units sold, most first."
        ),
        "gold_sql": (
            "SELECT ar.Name, SUM(il.Quantity) AS units FROM Artist ar "
            "JOIN Album al ON al.ArtistId = ar.ArtistId "
            "JOIN Track t ON t.AlbumId = al.AlbumId "
            "JOIN InvoiceLine il ON il.TrackId = t.TrackId "
            "GROUP BY ar.ArtistId, ar.Name ORDER BY units DESC, ar.Name LIMIT 3"
        ),
    },
    {
        "source_id": "chinook/026",
        "question": (
            "Give the names of tracks that appear in more than three playlists, "
            "ordered by track name."
        ),
        "gold_sql": (
            "SELECT t.Name FROM Track t "
            "JOIN PlaylistTrack pt ON pt.TrackId = t.TrackId "
            "GROUP BY t.TrackId, t.Name HAVING COUNT(pt.PlaylistId) > 3 "
            "ORDER BY t.Name"
        ),
    },
    {
        "source_id": "chinook/027",
        "question": (
            "Give the first and last names of customers whose total spending is "
            "above the average total spending across all customers."
        ),
        "gold_sql": (
            "SELECT c.FirstName, c.LastName FROM Customer c "
            "JOIN Invoice i ON i.CustomerId = c.CustomerId "
            "GROUP BY c.CustomerId, c.FirstName, c.LastName "
            "HAVING SUM(i.Total) > (SELECT AVG(s) FROM "
            "(SELECT SUM(Total) AS s FROM Invoice GROUP BY CustomerId))"
        ),
    },
    {
        "source_id": "chinook/028",
        "question": (
            "Give the five albums with the longest total playing time, reporting the "
            "album title, the artist name and that total in milliseconds, longest "
            "first."
        ),
        "gold_sql": (
            "SELECT al.Title, ar.Name, SUM(t.Milliseconds) AS total_ms FROM Album al "
            "JOIN Artist ar ON ar.ArtistId = al.ArtistId "
            "JOIN Track t ON t.AlbumId = al.AlbumId "
            "GROUP BY al.AlbumId, al.Title, ar.Name "
            "ORDER BY total_ms DESC, al.Title LIMIT 5"
        ),
    },
    {
        "source_id": "chinook/029",
        "question": (
            "Give the names of artists who have no albums in the database."
        ),
        "gold_sql": (
            "SELECT Name FROM Artist WHERE ArtistId NOT IN "
            "(SELECT ArtistId FROM Album)"
        ),
    },
    {
        "source_id": "chinook/030",
        "question": (
            "For each support employee, give the first name, last name and the total "
            "revenue invoiced to the customers they support, where that revenue "
            "exceeds four hundred, largest first."
        ),
        "gold_sql": (
            "SELECT e.FirstName, e.LastName, SUM(i.Total) AS revenue FROM Employee e "
            "JOIN Customer c ON c.SupportRepId = e.EmployeeId "
            "JOIN Invoice i ON i.CustomerId = c.CustomerId "
            "GROUP BY e.EmployeeId, e.FirstName, e.LastName "
            "HAVING SUM(i.Total) > 400 ORDER BY revenue DESC, e.LastName"
        ),
    },
    {
        "source_id": "chinook/031",
        "question": (
            "Which three genres were bought by the largest number of distinct "
            "customers? Give the genre name and that number of customers, most "
            "first."
        ),
        "gold_sql": (
            "SELECT g.Name, COUNT(DISTINCT i.CustomerId) AS buyers FROM Genre g "
            "JOIN Track t ON t.GenreId = g.GenreId "
            "JOIN InvoiceLine il ON il.TrackId = t.TrackId "
            "JOIN Invoice i ON i.InvoiceId = il.InvoiceId "
            "GROUP BY g.GenreId, g.Name ORDER BY buyers DESC, g.Name LIMIT 3"
        ),
    },
    {
        "source_id": "chinook/032",
        "question": (
            "Give the names of artists whose tracks span more than two distinct "
            "genres, ordered by artist name."
        ),
        "gold_sql": (
            "SELECT ar.Name FROM Artist ar "
            "JOIN Album al ON al.ArtistId = ar.ArtistId "
            "JOIN Track t ON t.AlbumId = al.AlbumId "
            "GROUP BY ar.ArtistId, ar.Name "
            "HAVING COUNT(DISTINCT t.GenreId) > 2 ORDER BY ar.Name"
        ),
    },
    {
        "source_id": "chinook/033",
        "question": (
            "Give the billing city and the number of invoices for cities that were "
            "invoiced more than five times, most invoices first."
        ),
        "gold_sql": (
            "SELECT BillingCity, COUNT(*) AS n FROM Invoice "
            "GROUP BY BillingCity HAVING COUNT(*) > 5 "
            "ORDER BY n DESC, BillingCity"
        ),
    },
]
