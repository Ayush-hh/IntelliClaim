import mysql.connector
from config import DB_CONFIG

def get_connection():
    connection = mysql.connector.connect(**DB_CONFIG)
    return connection
