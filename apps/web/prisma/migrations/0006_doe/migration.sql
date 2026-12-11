-- AlterEnum
ALTER TYPE "AnalysisType" ADD VALUE 'DOE';

-- AlterTable
ALTER TABLE "Dataset" ADD COLUMN     "designId" TEXT;

-- CreateTable
CREATE TABLE "ExperimentDesign" (
    "id" TEXT NOT NULL,
    "projectId" TEXT NOT NULL,
    "name" TEXT NOT NULL,
    "goal" TEXT NOT NULL,
    "designKey" TEXT NOT NULL,
    "config" JSONB NOT NULL,
    "runs" JSONB NOT NULL,
    "createdById" TEXT NOT NULL,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "ExperimentDesign_pkey" PRIMARY KEY ("id")
);

-- CreateIndex
CREATE INDEX "ExperimentDesign_projectId_idx" ON "ExperimentDesign"("projectId");

-- AddForeignKey
ALTER TABLE "Dataset" ADD CONSTRAINT "Dataset_designId_fkey" FOREIGN KEY ("designId") REFERENCES "ExperimentDesign"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "ExperimentDesign" ADD CONSTRAINT "ExperimentDesign_projectId_fkey" FOREIGN KEY ("projectId") REFERENCES "Project"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "ExperimentDesign" ADD CONSTRAINT "ExperimentDesign_createdById_fkey" FOREIGN KEY ("createdById") REFERENCES "User"("id") ON DELETE RESTRICT ON UPDATE CASCADE;

