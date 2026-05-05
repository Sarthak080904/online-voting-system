CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    password VARCHAR(255) NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    role VARCHAR(10) CHECK (role IN ('admin', 'voter')) NOT NULL,
    approved BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE elections (
    id SERIAL PRIMARY KEY,
    title VARCHAR(100) NOT NULL,
    description TEXT,
    start_date TIMESTAMPTZ NOT NULL,
    end_date TIMESTAMPTZ NOT NULL,
    status VARCHAR(20) CHECK (status IN ('upcoming', 'ongoing', 'completed')) NOT NULL,
    created_by INTEGER REFERENCES users(id),
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE candidates (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    bio TEXT,
    election_id INTEGER REFERENCES elections(id) ON DELETE CASCADE,
    votes INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE votes (
    id SERIAL PRIMARY KEY,
    voter_id INTEGER REFERENCES users(id),
    election_id INTEGER REFERENCES elections(id) ON DELETE CASCADE,
    candidate_id INTEGER REFERENCES candidates(id) ON DELETE CASCADE,
    voted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (voter_id, election_id)
);

CREATE TABLE candidate_applications (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    election_id INTEGER REFERENCES elections(id) ON DELETE CASCADE,
    name VARCHAR(100) NOT NULL,
    bio TEXT,
    status VARCHAR(20) DEFAULT 'pending',
    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO users (username, password, email, role, approved)
VALUES ('admin', '$2b$12$Xo0rXz5z9z9z9z9z9z9z9u1z9z9z9z9z9z9z9z9z9z9z9z9z9z9z', 'admin@example.com', 'admin', TRUE)
ON CONFLICT (username) DO NOTHING;

UPDATE users SET password = '32768:8:1$OEEtpyvR1f3AhpdE$642d0636bc33471336e5ae8935a0235f5a746a23f5a7d99fbf94270679f01611acea60c83522667859b91aafcea55a1a451209952df38ada77d6903fd542c1ff' WHERE username = 'admin';