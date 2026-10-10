#include "DMC5AnimationValidationLibrary.h"

#include "Animation/AnimData/IAnimationDataController.h"
#include "Animation/AnimData/IAnimationDataModel.h"
#include "Animation/AnimSequence.h"
#include "Animation/AnimBoneCompressionSettings.h"
#include "Animation/AnimCompress_BitwiseCompressOnly.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/Engine.h"
#include "Engine/SceneCapture2D.h"
#include "Engine/World.h"
#include "Engine/SkeletalMesh.h"
#include "DMC5LocomotionAnimInstance.h"
#include "Rendering/SkeletalMeshRenderData.h"
#include "Rendering/SkinWeightVertexBuffer.h"
#include "RenderingThread.h"

bool UDMC5AnimationValidationLibrary::FinalizeAuthoredSequence(UAnimSequence* Sequence)
{
#if WITH_EDITOR
	if (!Sequence || !Sequence->GetPathName().StartsWith(TEXT("/Game/DMC5/Vergil/Validation_20261010/Anims/")))
	{
		return false;
	}

	UAnimBoneCompressionSettings* Settings = NewObject<UAnimBoneCompressionSettings>(Sequence, TEXT("AuthorValidationCompression"));
	UAnimCompress_BitwiseCompressOnly* Codec = NewObject<UAnimCompress_BitwiseCompressOnly>(Settings);
	Codec->TranslationCompressionFormat = ACF_None;
	Codec->RotationCompressionFormat = ACF_None;
	Codec->ScaleCompressionFormat = ACF_None;
	Settings->Codecs.Add(Codec);
	Settings->ErrorThreshold = 0.0f;
	Settings->bForceBelowThreshold = true;
	Sequence->BoneCompressionSettings = Settings;
	Sequence->GetController().NotifyPopulated();
	Sequence->CacheDerivedDataForCurrentPlatform();
	Sequence->WaitOnExistingCompression();
	Sequence->MarkPackageDirty();
	const IAnimationDataModel* Model = Sequence->GetDataModel();
	return Model && Sequence->GetSamplingFrameRate() == Model->GetFrameRate()
		&& Sequence->GetNumberOfSampledKeys() == Model->GetNumberOfKeys();
#else
	return false;
#endif
}

bool UDMC5AnimationValidationLibrary::EvaluatePreviewPose(USkeletalMeshComponent* Component, UAnimSequence* Sequence, float Position)
{
	if (!Component || !Sequence || !Component->GetSkeletalMeshAsset())
	{
		return false;
	}

	Component->SetForceRefPose(false);
	Component->SetAnimationMode(EAnimationMode::AnimationSingleNode);
	Component->PlayAnimation(Sequence, false);
	Component->SetPosition(Position, false);
	Component->SetPlayRate(0.0f);
	Component->TickAnimation(0.0f, false);
	Component->RefreshBoneTransforms();
	Component->CompleteParallelAnimationEvaluation(true);
	Component->UpdateComponentToWorld();
	Component->MarkRenderTransformDirty();
	Component->MarkRenderDynamicDataDirty();
	FlushRenderingCommands();
	return true;
}

ASceneCapture2D* UDMC5AnimationValidationLibrary::SpawnRuntimeCapture(UObject* WorldContextObject)
{
	UWorld* World = GEngine ? GEngine->GetWorldFromContextObject(WorldContextObject, EGetWorldErrorMode::ReturnNull) : nullptr;
	if (!World || World->WorldType != EWorldType::PIE)
	{
		return nullptr;
	}
	return World->SpawnActor<ASceneCapture2D>();
}

FDMC5CoatVertexValidation UDMC5AnimationValidationLibrary::EvaluateCoatVertices(USkeletalMeshComponent* Component)
{
	FDMC5CoatVertexValidation Result;
	UDMC5LocomotionAnimInstance* Instance = Component ? Cast<UDMC5LocomotionAnimInstance>(Component->GetAnimInstance()) : nullptr;
	USkeletalMesh* Mesh = Component ? Component->GetSkeletalMeshAsset() : nullptr;
	FSkeletalMeshRenderData* RenderData = Mesh ? Mesh->GetResourceForRendering() : nullptr;
	if (!Instance || !RenderData || RenderData->LODRenderData.IsEmpty())
	{
		return Result;
	}
	TArray<FMatrix44f> BaseMatrices;
	Instance->GetPreChainSkinningMatrices(BaseMatrices);
	if (BaseMatrices.IsEmpty())
	{
		return Result;
	}
	TArray<FMatrix44f> SimulatedMatrices;
	Component->GetCurrentRefToLocalMatrices(SimulatedMatrices, 0);
	FSkeletalMeshLODRenderData& Lod = RenderData->LODRenderData[0];
	FSkinWeightVertexBuffer* Weights = Component->GetSkinWeightBuffer(0);
	if (!Weights || SimulatedMatrices.Num() != BaseMatrices.Num())
	{
		return Result;
	}
	double TotalOffset = 0.0;
	for (const FSkelMeshRenderSection& Section : Lod.RenderSections)
	{
		for (uint32 Vertex = Section.BaseVertexIndex; Vertex < Section.BaseVertexIndex + Section.NumVertices; Vertex += 8)
		{
			bool bCoat = false;
			FVector3f Base = FVector3f::ZeroVector;
			FVector3f Simulated = FVector3f::ZeroVector;
			const FVector3f BindPosition = Lod.StaticVertexBuffers.PositionVertexBuffer.VertexPosition(Vertex);
			for (uint32 Influence = 0; Influence < Weights->GetMaxBoneInfluences(); ++Influence)
			{
				if (Weights->GetBoneWeight(Vertex, Influence) > 0)
				{
					const uint32 LocalBone = Weights->GetBoneIndex(Vertex, Influence);
					if (!Section.BoneMap.IsValidIndex(LocalBone))
					{
						return FDMC5CoatVertexValidation();
					}
					const int32 BoneIndex = Section.BoneMap[LocalBone];
					const float Weight = static_cast<float>(Weights->GetBoneWeight(Vertex, Influence)) / 65535.0f;
					Base += FVector3f(BaseMatrices[BoneIndex].TransformPosition(BindPosition)) * Weight;
					Simulated += FVector3f(SimulatedMatrices[BoneIndex].TransformPosition(BindPosition)) * Weight;
					if (Mesh->GetRefSkeleton().GetBoneName(BoneIndex).ToString().StartsWith(TEXT("CoatCloth_")))
					{
						bCoat = true;
					}
				}
			}
			const float Offset = FVector3f::Dist(Base, Simulated);
			if (bCoat)
			{
				++Result.CoatVertexCount;
				Result.MaxCoatVertexOffsetCm = FMath::Max(Result.MaxCoatVertexOffsetCm, Offset);
				TotalOffset += Offset;
			}
			else
			{
				Result.MaxBodyVertexOffsetCm = FMath::Max(Result.MaxBodyVertexOffsetCm, Offset);
			}
		}
	}
	Result.MeanCoatVertexOffsetCm = Result.CoatVertexCount > 0 ? TotalOffset / Result.CoatVertexCount : 0.0;
	return Result;
}
