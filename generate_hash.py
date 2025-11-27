# generate_hash.py
import bcrypt
import getpass

password = getpass.getpass("Enter password: ")
hashed = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
print("\nHashed password (copy to .env):")
print(hashed.decode('utf-8'))