#include "DMC5NeroCharacter.h"

#include "DMC5LocomotionAnimInstance.h"
#include "DMC5LocomotionData.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"

void ADMC5NeroCharacter::BeginPlay()
{
	Super::BeginPlay();
	USkeletalMeshComponent* MeshComponent = GetMesh();
	if (LocomotionData && MeshComponent && MeshComponent->GetSkeletalMeshAsset()
		&& LocomotionData->IsValid(MeshComponent->GetSkeletalMeshAsset()->GetSkeleton()))
	{
		MeshComponent->SetAnimInstanceClass(UDMC5LocomotionAnimInstance::StaticClass());
	}
}
