-- Datasets keep their parsed table in Postgres instead of an object store.
ALTER TABLE "Dataset" DROP COLUMN "storageKey",
ADD COLUMN "data" BYTEA;
