-- Migration: add isReplied column to comments table
ALTER TABLE comments ADD COLUMN IF NOT EXISTS isReplied INTEGER DEFAULT 0;