import sqlite3
from pathlib import Path
import pandas as pd
import streamlit as st

# 1. Page setup
st.set_page_config(page_title="Reel Insights", layout="wide")
st.title("🎬 Reel Insights")
st.caption("Exploratory Data Analysis of the Global Movie Industry (TMDB)")

# 2. Database
db = Path(__file__).parent / "tmdb.db"

if not db.exists():
    st.error("Database not found!")
    st.stop()

con = sqlite3.connect(db)

movies = pd.read_sql("SELECT * FROM movies", con)
genres = pd.read_sql("SELECT * FROM genres", con)
mg = pd.read_sql("SELECT * FROM movie_genres", con)
cast = pd.read_sql('SELECT * FROM "cast"', con)

# 3. Prepare data
movies["year"] = pd.to_datetime(movies["release_date"], errors="coerce").dt.year

for col in ["budget", "revenue", "vote_average"]:
    movies[col] = pd.to_numeric(movies[col], errors="coerce")

movies["original_language"] = movies["original_language"].fillna("Unknown")
mg = mg.merge(genres, on="genre_id")

# 4. Navigation
page = st.sidebar.radio("Navigation", ["Filters", "Dashboard", "SQL Query Explorer"])

# 5. Filter settings
year_min = int(movies["year"].min()) if movies["year"].notna().any() else 1900
year_max = int(movies["year"].max()) if movies["year"].notna().any() else 2026
year_max = max(year_max, year_min + 1)

defaults = {
    "genre": "All",
    "language": "All",
    "rating": 0.0,
    "years": (year_min, year_max)
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value

# 6. Apply filters
def filter_movies():
    df = movies.copy()

    if st.session_state.genre != "All":
        ids = mg[mg["genre_name"] == st.session_state.genre]["movie_id"]
        df = df[df["movie_id"].isin(ids)]

    if st.session_state.language != "All":
        df = df[df["original_language"] == st.session_state.language]

    if st.session_state.rating > 0:
        df = df[df["vote_average"] >= st.session_state.rating]

    if st.session_state.years != defaults["years"]:
        start, end = st.session_state.years
        df = df[df["year"].between(start, end)]

    return df

# 7. Filters page
if page == "Filters":
    st.header("🎛️ Movie Filters")

    a, b = st.columns(2)

    with a:
        st.selectbox(
            "Genre",
            ["All"] + sorted(genres["genre_name"].dropna().unique()),
            key="genre"
        )

        st.selectbox(
            "Language",
            ["All"] + sorted(movies["original_language"].unique()),
            key="language"
        )

    with b:
        st.slider("Minimum Rating", 0.0, 10.0, key="rating")
        st.slider("Release Year", year_min, year_max, key="years")

    if st.button("Reset Filters"):
        for key, value in defaults.items():
            st.session_state[key] = value
        st.rerun()

    df = filter_movies()

    st.metric("Matching Movies", len(df))
    st.dataframe(
        df[["title", "release_date", "original_language", "vote_average"]],
        use_container_width=True,
        hide_index=True
    )

# 8. Dashboard
elif page == "Dashboard":
    df = filter_movies()
    gdf = df.merge(mg, on="movie_id")

    st.header("📊 Movie Dashboard")

    a, b, c, d = st.columns(4)

    a.metric("Movies", len(df))
    b.metric("Genres", gdf["genre_name"].nunique())
    c.metric("Actors", cast[cast["movie_id"].isin(df["movie_id"])]["person_id"].nunique())
    d.metric("Average Rating", f"{df['vote_average'].mean():.2f}" if not df.empty else "N/A")

    st.subheader("Top 10 Movies by Revenue")
    top = df[df["revenue"] > 0].nlargest(10, "revenue")

    if not top.empty:
        st.bar_chart(top.set_index("title")["revenue"])

    st.subheader("Movies by Genre")
    if not gdf.empty:
        st.bar_chart(gdf["genre_name"].value_counts())

    st.subheader("Budget vs Revenue")
    financial = df[(df["budget"] > 0) & (df["revenue"] > 0)]

    if not financial.empty:
        st.scatter_chart(financial, x="budget", y="revenue")

    st.info(f"Showing {len(df)} movies across {gdf['genre_name'].nunique()} genres.")

# 9. SQL Query Explorer
else:
    st.header("🔎 SQL Query Explorer")

    questions = [
        "1. Action Movies After 2015",
        "2. Top 10 Highest Grossing Movies",
        "3. Average Budget and Revenue by Genre",
        "4. Top 10 Actors",
        "5. Directors With More Than 3 Movies",
        "6. Top 10 Keywords",
        "7. Above Average Budget and Below Average Revenue",
        "8. Actors by Director",
        "9. Highest Rated Genre",
        "10. Movies With Most Keywords"
    ]

    queries = [
        # 1
        """
        SELECT DISTINCT m.title, m.release_date
        FROM movies m
        JOIN movie_genres mg ON m.movie_id = mg.movie_id
        JOIN genres g ON mg.genre_id = g.genre_id
        WHERE g.genre_name = 'Action' AND m.release_date > '2015-12-31'
        ORDER BY m.release_date DESC
        """,

        # 2
        """
        SELECT m.title, m.revenue, GROUP_CONCAT(g.genre_name, ', ') AS genres
        FROM movies m
        JOIN movie_genres mg ON m.movie_id = mg.movie_id
        JOIN genres g ON mg.genre_id = g.genre_id
        GROUP BY m.movie_id ORDER BY m.revenue DESC LIMIT 10
        """,

        # 3
        """
        SELECT g.genre_name, AVG(NULLIF(m.budget, 0)) AS avg_budget,
               AVG(NULLIF(m.revenue, 0)) AS avg_revenue, COUNT(*) AS movie_count
        FROM genres g
        JOIN movie_genres mg ON g.genre_id = mg.genre_id
        JOIN movies m ON mg.movie_id = m.movie_id
        GROUP BY g.genre_name ORDER BY avg_revenue DESC
        """,

        # 4
        """
        SELECT actor_name, COUNT(DISTINCT movie_id) AS movie_count
        FROM "cast" GROUP BY person_id, actor_name
        ORDER BY movie_count DESC LIMIT 10
        """,

        # 5
        """
        SELECT person_name AS director_name, COUNT(DISTINCT movie_id) AS movie_count
        FROM crew WHERE LOWER(TRIM(job)) = 'director'
        GROUP BY person_id, person_name
        HAVING COUNT(DISTINCT movie_id) > 3 ORDER BY movie_count DESC
        """,

        # 6
        """
        SELECT keyword_name, COUNT(DISTINCT movie_id) AS movie_count
        FROM movie_keywords GROUP BY keyword_name
        ORDER BY movie_count DESC LIMIT 10
        """,

        # 7
        """
        SELECT title, release_date, budget, revenue, revenue - budget AS profit
        FROM movies
        WHERE budget > (SELECT AVG(NULLIF(budget, 0)) FROM movies)
        AND revenue < (SELECT AVG(NULLIF(revenue, 0)) FROM movies)
        AND revenue > 0 ORDER BY budget DESC
        """,

        # 8
        """
        SELECT DISTINCT ca.actor_name, m.title AS movie_title,
               m.release_date, ca.character_name
        FROM "cast" ca
        JOIN crew cr ON ca.movie_id = cr.movie_id
        JOIN movies m ON ca.movie_id = m.movie_id
        WHERE LOWER(TRIM(cr.job)) = 'director'
        AND LOWER(TRIM(cr.person_name)) = LOWER(TRIM(?))
        ORDER BY m.release_date DESC
        """,

        # 9
        """
        SELECT g.genre_name, AVG(m.vote_average) AS avg_rating,
               COUNT(DISTINCT m.movie_id) AS movie_count
        FROM genres g
        JOIN movie_genres mg ON g.genre_id = mg.genre_id
        JOIN movies m ON mg.movie_id = m.movie_id
        WHERE m.vote_average > 0
        GROUP BY g.genre_name HAVING COUNT(DISTINCT m.movie_id) >= 20
        ORDER BY avg_rating DESC LIMIT 1
        """,

        # 10
        """
        SELECT m.title, m.release_date,
               COUNT(DISTINCT mk.keyword_id) AS keyword_count
        FROM movies m
        JOIN movie_keywords mk ON m.movie_id = mk.movie_id
        GROUP BY m.movie_id ORDER BY keyword_count DESC LIMIT 10
        """
    ]

    question = st.selectbox("Choose SQL Question", questions)
    index = questions.index(question)

    director = None
    if index == 7:
        director = st.text_input("Director Name", "Christopher Nolan")

    query = queries[index]

    with st.expander("View SQL Query"):
        st.code(query, language="sql")

    try:
        params = (director,) if index == 7 else None
        answer = pd.read_sql_query(query, con, params=params)

        st.subheader("Query Results")
        st.dataframe(answer, use_container_width=True, hide_index=True)

        numbers = answer.select_dtypes(include="number").columns.tolist()

        if not answer.empty and numbers:
            x, y = answer.columns[0], numbers[-1]
            if x != y:
                st.bar_chart(answer.set_index(x)[y])

        st.info(f"This query returned {len(answer)} records.")

    except Exception as e:
        st.error(f"SQL Error: {e}")

con.close()

