#pragma once

#include "CoreMinimal.h"
#include "Engine/DataAsset.h"
#include "DMC5ChainData.generated.h"

USTRUCT(BlueprintType)
struct FDMC5ChainNode
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	FName Bone;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	FVector LimitAxisLocal = FVector::ForwardVector;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	FVector HingeNormalLocal = FVector::UpVector;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	float AngleLimitRadians = PI;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	float CollisionRadiusCm = 0.0f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	int32 AngleMode = 1;
};

USTRUCT(BlueprintType)
struct FDMC5ChainGroup
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	TArray<FDMC5ChainNode> Nodes;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain", meta = (ClampMin = "1"))
	int32 PinnedNodeCount = 2;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	FVector GravityCmPerSecondSquared = FVector(0.0, 0.0, -980.0);

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	float SourceDamping = 0.05f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	float SourceSpringForce = 0.005f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	float VelocityLimitCmPerSecond = 300.0f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	float Friction = 0.2f;
};

USTRUCT(BlueprintType)
struct FDMC5ChainCollider
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	FName FirstBone;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	FName SecondBone;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	FVector FirstOffsetCm = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	FVector SecondOffsetCm = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	float RadiusCm = 0.0f;
};

USTRUCT(BlueprintType)
struct FDMC5ChainLink
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	int32 GroupA = 0;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	int32 GroupB = 0;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	int32 NodeCount = 0;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	int32 Mode = 0;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	float ShrinkCoefficient = 0.0f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	float ExpandCoefficient = 1.0f;
};

UCLASS(BlueprintType)
class MOBILELIGHTSTUDY_API UDMC5ChainData : public UDataAsset
{
	GENERATED_BODY()

public:
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	TArray<FDMC5ChainGroup> Groups;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	TArray<FDMC5ChainCollider> Colliders;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	TArray<FDMC5ChainLink> Links;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5 Chain")
	FString SourceChainSha256;
};
