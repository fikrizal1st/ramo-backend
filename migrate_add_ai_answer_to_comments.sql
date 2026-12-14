-- Migration: add ai_answer column to comments table
ALTER TABLE comments ADD COLUMN IF NOT EXISTS ai_answer TEXT;