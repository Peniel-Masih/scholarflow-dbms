# scholarflow-dbms

We took the 80-student students table and extended it into a 3NF relational database (college.db) with four more tables linked by primary and foreign keys. Our Python backend (server.py) connects directly to the database using raw SQL—no ORM—and serves a web dashboard where you can do full CRUD, auto-match eligible students using multi-table joins, enforce slot caps with SQL triggers, and disburse funds using ACID transactions. The bottom bar shows every live SQL query as it executes
