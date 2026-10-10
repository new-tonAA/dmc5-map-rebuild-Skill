#pragma once

#include "Kismet/BlueprintFunctionLibrary.h"
#include "DMC5AnimationValidationLibrary.generated.h"

class UAnimSequence;
class USkeletalMeshComponent;
class ASceneCapture2D;

USTRUCT(BlueprintType)
struct FDMC5CoatVertexValidation
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "DMC5|Validation")
	int32 CoatVertexCount = 0;

	UPROPERTY(BlueprintReadOnly, Category = "DMC5|Validation")
	float MaxCoatVertexOffsetCm = 0.0f;

	UPROPERTY(BlueprintReadOnly, Category = "DMC5|Validation")
	float MaxBodyVertexOffsetCm = 0.0f;

	UPROPERTY(BlueprintReadOnly, Category = "DMC5|Validation")
	float MeanCoatVertexOffsetCm = 0.0f;
};

UCLASS()
class MOBILELIGHTSTUDY_API UDMC5AnimationValidationLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintCallable, Category = "DMC5|Validation")
	static bool FinalizeAuthoredSequence(UAnimSequence* Sequence);

	UFUNCTION(BlueprintCallable, Category = "DMC5|Validation")
	static bool EvaluatePreviewPose(USkeletalMeshComponent* Component, UAnimSequence* Sequence, float Position);

	UFUNCTION(BlueprintCallable, Category = "DMC5|Validation", meta = (WorldContext = "WorldContextObject"))
	static ASceneCapture2D* SpawnRuntimeCapture(UObject* WorldContextObject);

	UFUNCTION(BlueprintCallable, Category = "DMC5|Validation")
	static FDMC5CoatVertexValidation EvaluateCoatVertices(USkeletalMeshComponent* Component);
};
