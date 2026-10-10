#pragma once

#include "CoreMinimal.h"
#include "Engine/DataAsset.h"
#include "DMC5LocomotionData.generated.h"

class UAnimSequence;
class USkeleton;

USTRUCT(BlueprintType)
struct FDMC5SourceGaitClip
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5")
	TObjectPtr<UAnimSequence> Sequence;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5")
	TArray<float> RootDistanceCurveCm;

	bool IsValid(const USkeleton* Skeleton) const;
	float DistanceAtPhase(float Phase) const;
	float TotalDistance() const;
	float Duration() const;
};

UCLASS(BlueprintType)
class MOBILELIGHTSTUDY_API UDMC5LocomotionData : public UDataAsset
{
	GENERATED_BODY()

public:
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5")
	FDMC5SourceGaitClip Idle;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5")
	FDMC5SourceGaitClip Walk;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5")
	FDMC5SourceGaitClip Jog;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5")
	FDMC5SourceGaitClip Run;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5")
	FDMC5SourceGaitClip WalkStart;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5")
	FDMC5SourceGaitClip RunStart;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5", meta = (ClampMin = "0"))
	float TransitionDuration = 0.2f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5", meta = (ClampMin = "0"))
	float MovingSpeedThreshold = 10.0f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5", meta = (ClampMin = "0"))
	float RunStartSpeedThreshold = 400.0f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5", meta = (ClampMin = "0", ClampMax = "1"))
	float WalkStartExitPhase = 0.0f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "DMC5", meta = (ClampMin = "0", ClampMax = "1"))
	float RunStartExitPhase = 0.0f;

	bool IsValid(const USkeleton* Skeleton) const;
};
