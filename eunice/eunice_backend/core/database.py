import sqlite3
from datetime import datetime
from typing import List, Dict, Any, Optional

from config import DB_PATH

def get_connection():
    # check_same_thread=False is needed since FastAPI/Starlette uses a thread pool
    return sqlite3.connect(DB_PATH, check_same_thread=False)

def init_db():
    """Create the necessary tables if they don't exist."""
    conn = get_connection()
    cursor = conn.cursor()
    
    # Conversations table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Messages table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER,
            role TEXT,
            content TEXT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (conversation_id) REFERENCES conversations (id)
        )
    ''')
    
    conn.commit()
    conn.close()

def create_conversation() -> int:
    """Create a new conversation and return its ID."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO conversations DEFAULT VALUES")
    conn.commit()
    conv_id = cursor.lastrowid
    conn.close()
    return conv_id

def save_message(conversation_id: int, role: str, content: str):
    """Save a message to a specific conversation."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO messages (conversation_id, role, content) VALUES (?, ?, ?)",
        (conversation_id, role, content)
    )
    conn.commit()
    conn.close()

def get_conversation_history(conversation_id: int, limit: int = 10) -> List[Dict[str, str]]:
    """Retrieve the most recent messages for a conversation."""
    conn = get_connection()
    cursor = conn.cursor()
    # We get the most recent 'limit' messages, ordered chronologically
    cursor.execute('''
        SELECT role, content FROM (
            SELECT role, content, timestamp 
            FROM messages 
            WHERE conversation_id = ? 
            ORDER BY timestamp DESC 
            LIMIT ?
        ) ORDER BY timestamp ASC
    ''', (conversation_id, limit))
    
    rows = cursor.fetchall()
    conn.close()
    
    return [{"role": row[0], "content": row[1]} for row in rows]

def get_recent_conversations(limit: int = 5) -> List[Dict[str, Any]]:
    """Retrieve the most recent conversations with their latest message snippet."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT c.id, c.created_at, m.content
        FROM conversations c
        LEFT JOIN (
            SELECT conversation_id, content, MAX(timestamp) 
            FROM messages 
            WHERE role = 'user' 
            GROUP BY conversation_id
        ) m ON c.id = m.conversation_id
        ORDER BY c.created_at DESC
        LIMIT ?
    ''', (limit,))
    
    rows = cursor.fetchall()
    conn.close()
    
    return [{"id": row[0], "created_at": row[1], "snippet": row[2] or "New Chat"} for row in rows]

