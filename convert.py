import csv


def convert_movies():
    """Convert movies.dat (MovieID::Title::Genres) to import/movies.csv."""
    with open('movies.dat', encoding='latin-1') as f_in, \
            open('import/movies.csv', 'w', newline='', encoding='utf-8') as f_out:
        writer = csv.writer(f_out)
        writer.writerow(['movieId', 'title', 'genres'])
        for line in f_in:
            parts = line.strip().split('::')
            writer.writerow(parts)


def convert_ratings():
    """Convert ratings.dat (UserID::MovieID::Rating::Timestamp) to import/ratings.csv."""
    with open('ratings.dat', encoding='latin-1') as f_in, \
            open('import/ratings.csv', 'w', newline='', encoding='utf-8') as f_out:
        writer = csv.writer(f_out)
        writer.writerow(['userId', 'movieId', 'rating', 'timestamp'])
        for line in f_in:
            parts = line.strip().split('::')
            writer.writerow(parts)


def convert_users():
    """Convert users.dat (UserID::Gender::Age::Occupation::Zip) to import/users.csv.

    The Zip column is dropped; only the first four fields are written.
    """
    with open('users.dat', encoding='latin-1') as f_in, \
            open('import/users.csv', 'w', newline='', encoding='utf-8') as f_out:
        writer = csv.writer(f_out)
        writer.writerow(['userId', 'gender', 'age', 'occupation'])
        for line in f_in:
            parts = line.strip().split('::')
            writer.writerow(parts[:4])


def main():
    """Run all .dat to .csv conversions."""
    convert_movies()
    convert_ratings()
    convert_users()


if __name__ == '__main__':
    main()
