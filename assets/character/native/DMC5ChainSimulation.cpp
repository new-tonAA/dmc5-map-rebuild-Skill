#include "DMC5ChainSimulation.h"

#include "Animation/AnimInstanceProxy.h"
#include "AnimationRuntime.h"

void FDMC5ChainSimulation::Initialize(const UDMC5ChainData* Data)
{
	Groups = Data ? Data->Groups : TArray<FDMC5ChainGroup>();
	Colliders = Data ? Data->Colliders : TArray<FDMC5ChainCollider>();
	Links = Data ? Data->Links : TArray<FDMC5ChainLink>();
	RuntimeGroups.Reset();
	PreviousColliders.Reset();
	BoneSerial = 0;
	UpdateIndex = 0;
	SimulatedUpdateIndex = MAX_uint64;
	bResetPending = true;
	bSimulationEnabled = false;
	ResetCount = 0;
	ComponentToWorld = FTransform::Identity;
	PreviousComponentToWorld = FTransform::Identity;
	for (const FDMC5ChainGroup& Group : Groups)
	{
		if (Group.Nodes.Num() < 2 || Group.Nodes.Num() > 128 || Group.PinnedNodeCount < 1
			|| Group.PinnedNodeCount >= Group.Nodes.Num() || Group.GravityCmPerSecondSquared.ContainsNaN()
			|| !FMath::IsFinite(Group.SourceDamping) || Group.SourceDamping < 0.0f || Group.SourceDamping >= 1.0f
			|| !FMath::IsFinite(Group.SourceSpringForce) || Group.SourceSpringForce < 0.0f
			|| !FMath::IsFinite(Group.VelocityLimitCmPerSecond) || Group.VelocityLimitCmPerSecond < 0.0f)
		{
			Groups.Reset();
			return;
		}
		for (const FDMC5ChainNode& Node : Group.Nodes)
		{
			if (Node.Bone.IsNone() || Node.LimitAxisLocal.ContainsNaN() || Node.LimitAxisLocal.IsNearlyZero()
				|| Node.HingeNormalLocal.ContainsNaN() || Node.HingeNormalLocal.IsNearlyZero()
				|| !FMath::IsFinite(Node.AngleLimitRadians) || Node.AngleLimitRadians < 0.0f || Node.AngleLimitRadians > PI
				|| !FMath::IsFinite(Node.CollisionRadiusCm) || Node.CollisionRadiusCm < 0.0f
				|| Node.AngleMode < 0 || Node.AngleMode > 2)
			{
				Groups.Reset();
				return;
			}
		}
	}
	for (const FDMC5ChainCollider& Collider : Colliders)
	{
		if (Collider.FirstBone.IsNone() || Collider.SecondBone.IsNone() || Collider.FirstOffsetCm.ContainsNaN()
			|| Collider.SecondOffsetCm.ContainsNaN() || !FMath::IsFinite(Collider.RadiusCm) || Collider.RadiusCm < 0.0f)
		{
			Groups.Reset();
			return;
		}
	}
	for (const FDMC5ChainLink& Link : Links)
	{
		if (!Groups.IsValidIndex(Link.GroupA) || !Groups.IsValidIndex(Link.GroupB) || Link.GroupA == Link.GroupB
			|| Link.NodeCount < 0 || Link.Mode < 0 || Link.Mode > 1 || !FMath::IsFinite(Link.ShrinkCoefficient)
			|| !FMath::IsFinite(Link.ExpandCoefficient) || Link.ShrinkCoefficient < 0.0f || Link.ExpandCoefficient < Link.ShrinkCoefficient)
		{
			Groups.Reset();
			return;
		}
	}
}

void FDMC5ChainSimulation::PreUpdate(const FTransform& ComponentTransform, float DeltaSeconds, bool bEnabled)
{
	if (ComponentTransform.ContainsNaN() || !FMath::IsFinite(DeltaSeconds) || DeltaSeconds < 0.0f)
	{
		FrameDelta = 0.0f;
		bResetPending = true;
		bSimulationEnabled = false;
		return;
	}
	PreviousComponentToWorld = ComponentToWorld;
	ComponentToWorld = ComponentTransform;
	FrameDelta = FMath::Clamp(DeltaSeconds, 0.0f, 0.1f);
	if (bSimulationEnabled != bEnabled || DeltaSeconds > 0.25f
		|| FVector::Dist(ComponentTransform.GetLocation(), PreviousComponentToWorld.GetLocation()) > 200.0f)
	{
		bResetPending = true;
	}
	bSimulationEnabled = bEnabled && !Groups.IsEmpty();
	++UpdateIndex;
}

bool FDMC5ChainSimulation::BindBones(FPoseContext& Output)
{
	const FBoneContainer& Bones = Output.Pose.GetBoneContainer();
	RuntimeGroups.SetNum(Groups.Num());
	TSet<int32> Bound;
	for (int32 GroupIndex = 0; GroupIndex < Groups.Num(); ++GroupIndex)
	{
		FRuntimeGroup& Runtime = RuntimeGroups[GroupIndex];
		Runtime = FRuntimeGroup();
		if (Groups[GroupIndex].Nodes.Num() < 2)
		{
			return false;
		}
		for (const FDMC5ChainNode& Node : Groups[GroupIndex].Nodes)
		{
			const int32 MeshIndex = Bones.GetPoseBoneIndexForBoneName(Node.Bone);
			const int32 Index = Bones.MakeCompactPoseIndex(FMeshPoseBoneIndex(MeshIndex)).GetInt();
			if (Index < 0 || Bound.Contains(Index))
			{
				return false;
			}
			if (!Runtime.BoneIndexes.IsEmpty() && Bones.GetParentBoneIndex(FCompactPoseBoneIndex(Index)).GetInt() != Runtime.BoneIndexes.Last())
			{
				return false;
			}
			Runtime.BoneIndexes.Add(Index);
			Bound.Add(Index);
		}
	}
	BoneSerial = Bones.GetSerialNumber();
	bResetPending = true;
	return true;
}

void FDMC5ChainSimulation::Evaluate(FPoseContext& Output)
{
	MaxDisplacementCm = 0.0f;
	MaxLengthErrorCm = 0.0f;
	SimulatedNodes = 0;
	CollisionContacts = 0;
	MaxPenetrationCm = 0.0f;
	if (!bSimulationEnabled)
	{
		return;
	}
	const FBoneContainer& Bones = Output.Pose.GetBoneContainer();
	if ((BoneSerial != Bones.GetSerialNumber() || RuntimeGroups.Num() != Groups.Num()) && !BindBones(Output))
	{
		RuntimeGroups.Reset();
		return;
	}
	TArray<FTransform> BaseComponentPose;
	BaseComponentPose.SetNumUninitialized(Output.Pose.GetNumBones());
	for (FCompactPoseBoneIndex Index : Output.Pose.ForEachBoneIndex())
	{
		const int32 Parent = Bones.GetParentBoneIndex(Index).GetInt();
		BaseComponentPose[Index.GetInt()] = Parent >= 0 ? Output.Pose[Index] * BaseComponentPose[Parent] : Output.Pose[Index];
	}
	TArray<TArray<FVector>> Targets;
	Targets.SetNum(Groups.Num());
	for (int32 GroupIndex = 0; GroupIndex < Groups.Num(); ++GroupIndex)
	{
		for (int32 Index : RuntimeGroups[GroupIndex].BoneIndexes)
		{
			Targets[GroupIndex].Add(ComponentToWorld.TransformPosition(BaseComponentPose[Index].GetLocation()));
		}
	}
	if (bResetPending)
	{
		for (int32 GroupIndex = 0; GroupIndex < Groups.Num(); ++GroupIndex)
		{
			FRuntimeGroup& Runtime = RuntimeGroups[GroupIndex];
			Runtime.Positions = Targets[GroupIndex];
			Runtime.Velocities.Init(FVector::ZeroVector, Runtime.Positions.Num());
			Runtime.PreviousTargets = Runtime.Positions;
			Runtime.Lengths.SetNum(Runtime.Positions.Num());
			Runtime.Lengths[0] = 0.0f;
			for (int32 NodeIndex = 1; NodeIndex < Runtime.Positions.Num(); ++NodeIndex)
			{
				Runtime.Lengths[NodeIndex] = FVector::Dist(Runtime.Positions[NodeIndex], Runtime.Positions[NodeIndex - 1]);
			}
		}
		bResetPending = false;
		++ResetCount;
		SimulatedUpdateIndex = UpdateIndex;
	}
	TArray<FColliderWorld> WorldColliders;
	for (const FDMC5ChainCollider& Collider : Colliders)
	{
		const int32 FirstIndex = Bones.MakeCompactPoseIndex(FMeshPoseBoneIndex(Bones.GetPoseBoneIndexForBoneName(Collider.FirstBone))).GetInt();
		const int32 SecondIndex = Bones.MakeCompactPoseIndex(FMeshPoseBoneIndex(Bones.GetPoseBoneIndexForBoneName(Collider.SecondBone))).GetInt();
		if (FirstIndex >= 0 && SecondIndex >= 0)
		{
			const FTransform& First = BaseComponentPose[FirstIndex];
			const FTransform& Second = BaseComponentPose[SecondIndex];
			WorldColliders.Add({ComponentToWorld.TransformPosition(First.GetLocation() + First.GetRotation().RotateVector(Collider.FirstOffsetCm)),
				ComponentToWorld.TransformPosition(Second.GetLocation() + Second.GetRotation().RotateVector(Collider.SecondOffsetCm)), Collider.RadiusCm});
		}
	}
	if (PreviousColliders.Num() != WorldColliders.Num() || SimulatedUpdateIndex == UpdateIndex)
	{
		PreviousColliders = WorldColliders;
	}
	if (SimulatedUpdateIndex != UpdateIndex && FrameDelta > SMALL_NUMBER)
	{
		const int32 Substeps = FMath::Clamp(FMath::CeilToInt(FrameDelta * 120.0f), 1, 12);
		const float Step = FrameDelta / Substeps;
		for (int32 Substep = 0; Substep < Substeps; ++Substep)
		{
			TArray<TArray<FVector>> BeforeStep;
			BeforeStep.SetNum(RuntimeGroups.Num());
			for (int32 GroupIndex = 0; GroupIndex < RuntimeGroups.Num(); ++GroupIndex)
			{
				BeforeStep[GroupIndex] = RuntimeGroups[GroupIndex].Positions;
			}
			const float Alpha = static_cast<float>(Substep + 1) / Substeps;
			TArray<FColliderWorld> StepColliders;
			for (int32 ColliderIndex = 0; ColliderIndex < WorldColliders.Num(); ++ColliderIndex)
			{
				const FColliderWorld& Current = WorldColliders[ColliderIndex];
				const FColliderWorld& Previous = PreviousColliders[ColliderIndex];
				StepColliders.Add({FMath::Lerp(Previous.First, Current.First, Alpha), FMath::Lerp(Previous.Second, Current.Second, Alpha), Current.Radius});
			}
			for (int32 GroupIndex = 0; GroupIndex < Groups.Num(); ++GroupIndex)
			{
				FRuntimeGroup& Runtime = RuntimeGroups[GroupIndex];
				const FDMC5ChainGroup& Group = Groups[GroupIndex];
				const int32 PinnedCount = FMath::Clamp(Group.PinnedNodeCount, 1, Runtime.Positions.Num() - 1);
				const float Damping = FMath::Pow(1.0f - FMath::Clamp(Group.SourceDamping, 0.0f, 0.99f), Step * 60.0f);
				for (int32 NodeIndex = PinnedCount; NodeIndex < Runtime.Positions.Num(); ++NodeIndex)
				{
					const FVector Target = FMath::Lerp(Runtime.PreviousTargets[NodeIndex], Targets[GroupIndex][NodeIndex], Alpha);
					const FVector TargetVelocity = (Targets[GroupIndex][NodeIndex] - Runtime.PreviousTargets[NodeIndex]) / FrameDelta;
					FVector RelativeVelocity = Runtime.Velocities[NodeIndex] - TargetVelocity;
					RelativeVelocity *= Damping;
					if (Group.VelocityLimitCmPerSecond > 0.0f)
					{
						RelativeVelocity = RelativeVelocity.GetClampedToMaxSize(Group.VelocityLimitCmPerSecond);
					}
					const FVector Acceleration = Group.GravityCmPerSecondSquared
						+ (Target - Runtime.Positions[NodeIndex]) * FMath::Max(0.0f, Group.SourceSpringForce) * 3600.0f;
					Runtime.Positions[NodeIndex] += (TargetVelocity + RelativeVelocity) * Step + Acceleration * Step * Step;
				}
				for (int32 NodeIndex = 0; NodeIndex < PinnedCount; ++NodeIndex)
				{
					Runtime.Positions[NodeIndex] = FMath::Lerp(Runtime.PreviousTargets[NodeIndex], Targets[GroupIndex][NodeIndex], Alpha);
				}
			}
			for (int32 Iteration = 0; Iteration < 8; ++Iteration)
			{
				for (const FDMC5ChainLink& Link : Links)
				{
					if (!RuntimeGroups.IsValidIndex(Link.GroupA) || !RuntimeGroups.IsValidIndex(Link.GroupB))
					{
						continue;
					}
					FRuntimeGroup& First = RuntimeGroups[Link.GroupA];
					FRuntimeGroup& Second = RuntimeGroups[Link.GroupB];
					const int32 FirstPinned = FMath::Clamp(Groups[Link.GroupA].PinnedNodeCount, 1, First.Positions.Num() - 1);
					const int32 SecondPinned = FMath::Clamp(Groups[Link.GroupB].PinnedNodeCount, 1, Second.Positions.Num() - 1);
					const int32 Count = FMath::Min3(Link.NodeCount, First.Positions.Num(), Second.Positions.Num());
					for (int32 Offset = 0; Offset < Count; ++Offset)
					{
						const int32 FirstNode = Link.Mode == 0 ? Offset : First.Positions.Num() - 1 - Offset;
						const int32 SecondNode = Link.Mode == 0 ? Offset : Second.Positions.Num() - 1 - Offset;
						const bool FirstMovable = FirstNode >= FirstPinned;
						const bool SecondMovable = SecondNode >= SecondPinned;
						if (!FirstMovable && !SecondMovable)
						{
							continue;
						}
						const float RestDistance = FVector::Dist(Targets[Link.GroupA][FirstNode], Targets[Link.GroupB][SecondNode]);
						const FVector Delta = Second.Positions[SecondNode] - First.Positions[FirstNode];
						const float Distance = Delta.Size();
						const float AllowedDistance = FMath::Clamp(Distance, RestDistance * Link.ShrinkCoefficient, RestDistance * Link.ExpandCoefficient);
						if (!FMath::IsNearlyEqual(Distance, AllowedDistance) && Distance > SMALL_NUMBER)
						{
							const FVector Correction = Delta * (0.5f * (Distance - AllowedDistance) / Distance);
							if (FirstMovable)
							{
								First.Positions[FirstNode] += Correction * (SecondMovable ? 0.5f : 1.0f);
							}
							if (SecondMovable)
							{
								Second.Positions[SecondNode] -= Correction * (FirstMovable ? 0.5f : 1.0f);
							}
						}
					}
				}
				for (int32 GroupIndex = 0; GroupIndex < Groups.Num(); ++GroupIndex)
				{
					FRuntimeGroup& Runtime = RuntimeGroups[GroupIndex];
					const FDMC5ChainGroup& Group = Groups[GroupIndex];
					const int32 PinnedCount = FMath::Clamp(Group.PinnedNodeCount, 1, Runtime.Positions.Num() - 1);
					for (int32 NodeIndex = PinnedCount; NodeIndex < Runtime.Positions.Num(); ++NodeIndex)
					{
						FVector& Position = Runtime.Positions[NodeIndex];
						const FDMC5ChainNode& Node = Group.Nodes[NodeIndex - 1];
						const FQuat Rotation = ComponentToWorld.GetRotation() * BaseComponentPose[Runtime.BoneIndexes[NodeIndex - 1]].GetRotation();
						const FVector Limit = Rotation.RotateVector(Node.LimitAxisLocal).GetSafeNormal();
						FVector Direction = (Position - Runtime.Positions[NodeIndex - 1]).GetSafeNormal(SMALL_NUMBER, Limit);
						if (Node.AngleMode == 2)
						{
							const FVector Normal = Rotation.RotateVector(Node.HingeNormalLocal).GetSafeNormal();
							Direction = FVector::VectorPlaneProject(Direction, Normal).GetSafeNormal(SMALL_NUMBER, Limit);
						}
						if (Node.AngleMode != 0)
						{
							const float Angle = FMath::Acos(FMath::Clamp(FVector::DotProduct(Direction, Limit), -1.0, 1.0));
							if (Angle > Node.AngleLimitRadians)
							{
								const FVector Tangent = (Direction - Limit * FVector::DotProduct(Direction, Limit)).GetSafeNormal();
								Direction = Limit * FMath::Cos(Node.AngleLimitRadians) + Tangent * FMath::Sin(Node.AngleLimitRadians);
							}
						}
						Position = Runtime.Positions[NodeIndex - 1] + Direction * Runtime.Lengths[NodeIndex];
						const float NodeRadius = Group.Nodes[NodeIndex].CollisionRadiusCm;
						if (NodeRadius > 0.0f)
						{
							for (const FColliderWorld& Collider : StepColliders)
							{
								const FVector Segment = Collider.Second - Collider.First;
								const double SegmentLength = Segment.SizeSquared();
								const double Along = SegmentLength > SMALL_NUMBER ? FMath::Clamp(FVector::DotProduct(Position - Collider.First, Segment) / SegmentLength, 0.0, 1.0) : 0.0;
								const FVector Closest = Collider.First + Segment * Along;
								const FVector Away = Position - Closest;
								const float Radius = Collider.Radius + NodeRadius;
								if (Away.SizeSquared() < Radius * Radius)
								{
									const FVector Parent = Runtime.Positions[NodeIndex - 1];
									const FVector ToObstacle = Closest - Parent;
									const double CenterDistance = ToObstacle.Size();
									const double Length = Runtime.Lengths[NodeIndex];
									if (CenterDistance > SMALL_NUMBER && Length > SMALL_NUMBER)
									{
										const FVector Axis = ToObstacle / CenterDistance;
										const double MaximumCosine = FMath::Clamp((Length * Length + CenterDistance * CenterDistance - Radius * Radius)
											/ (2.0 * Length * CenterDistance), -1.0, 1.0);
										const FVector CurrentDirection = (Position - Parent).GetSafeNormal();
										FVector Tangent = FVector::VectorPlaneProject(CurrentDirection, Axis).GetSafeNormal();
										if (Tangent.IsNearlyZero())
										{
											Tangent = FVector::VectorPlaneProject(Limit, Axis).GetSafeNormal();
										}
										if (Tangent.IsNearlyZero())
										{
											FVector OtherAxis;
											Axis.FindBestAxisVectors(Tangent, OtherAxis);
										}
										Position = Parent + (Axis * MaximumCosine + Tangent * FMath::Sqrt(FMath::Max(0.0, 1.0 - MaximumCosine * MaximumCosine))) * Length;
									}
									++CollisionContacts;
								}
							}
						}
					}
				}
			}
			for (int32 GroupIndex = 0; GroupIndex < RuntimeGroups.Num(); ++GroupIndex)
			{
				FRuntimeGroup& Runtime = RuntimeGroups[GroupIndex];
				for (int32 NodeIndex = 0; NodeIndex < Runtime.Positions.Num(); ++NodeIndex)
				{
					Runtime.Velocities[NodeIndex] = (Runtime.Positions[NodeIndex] - BeforeStep[GroupIndex][NodeIndex]) / Step;
				}
			}
		}
		for (int32 GroupIndex = 0; GroupIndex < Groups.Num(); ++GroupIndex)
		{
			RuntimeGroups[GroupIndex].PreviousTargets = Targets[GroupIndex];
		}
		SimulatedUpdateIndex = UpdateIndex;
	}
	PreviousColliders = WorldColliders;
	TMap<int32, FTransform> SimulatedPose;
	for (int32 GroupIndex = 0; GroupIndex < Groups.Num(); ++GroupIndex)
	{
		const FRuntimeGroup& Runtime = RuntimeGroups[GroupIndex];
		const int32 PinnedCount = FMath::Clamp(Groups[GroupIndex].PinnedNodeCount, 1, Runtime.Positions.Num() - 1);
		FQuat LastRotationDelta = FQuat::Identity;
		for (int32 NodeIndex = 0; NodeIndex < Runtime.Positions.Num(); ++NodeIndex)
		{
			const int32 BoneIndex = Runtime.BoneIndexes[NodeIndex];
			FTransform Pose = BaseComponentPose[BoneIndex];
			Pose.SetLocation(ComponentToWorld.InverseTransformPosition(Runtime.Positions[NodeIndex]));
			if (NodeIndex >= PinnedCount && NodeIndex + 1 < Runtime.Positions.Num())
			{
				const FVector Original = BaseComponentPose[Runtime.BoneIndexes[NodeIndex + 1]].GetLocation() - BaseComponentPose[BoneIndex].GetLocation();
				const FVector Simulated = ComponentToWorld.InverseTransformVectorNoScale(Runtime.Positions[NodeIndex + 1] - Runtime.Positions[NodeIndex]);
				LastRotationDelta = FQuat::FindBetweenNormals(Original.GetSafeNormal(), Simulated.GetSafeNormal());
			}
			if (NodeIndex >= PinnedCount)
			{
				Pose.SetRotation((LastRotationDelta * Pose.GetRotation()).GetNormalized());
			}
			SimulatedPose.Add(BoneIndex, Pose);
			MaxDisplacementCm = FMath::Max(MaxDisplacementCm, static_cast<float>(FVector::Dist(Runtime.Positions[NodeIndex], Targets[GroupIndex][NodeIndex])));
			if (NodeIndex > 0)
			{
				MaxLengthErrorCm = FMath::Max(MaxLengthErrorCm, FMath::Abs(static_cast<float>(FVector::Dist(Runtime.Positions[NodeIndex], Runtime.Positions[NodeIndex - 1])) - Runtime.Lengths[NodeIndex]));
			}
			if (Groups[GroupIndex].Nodes[NodeIndex].CollisionRadiusCm > 0.0f && NodeIndex >= PinnedCount)
			{
				for (const FColliderWorld& Collider : WorldColliders)
				{
					const FVector Closest = FMath::ClosestPointOnSegment(Runtime.Positions[NodeIndex], Collider.First, Collider.Second);
					MaxPenetrationCm = FMath::Max(MaxPenetrationCm, Collider.Radius + Groups[GroupIndex].Nodes[NodeIndex].CollisionRadiusCm
						- static_cast<float>(FVector::Dist(Runtime.Positions[NodeIndex], Closest)));
				}
			}
			++SimulatedNodes;
		}
	}
	TArray<FTransform> FinalComponentPose;
	FinalComponentPose.SetNumUninitialized(Output.Pose.GetNumBones());
	for (FCompactPoseBoneIndex Index : Output.Pose.ForEachBoneIndex())
	{
		const int32 Parent = Bones.GetParentBoneIndex(Index).GetInt();
		if (const FTransform* Simulated = SimulatedPose.Find(Index.GetInt()))
		{
			Output.Pose[Index] = Parent >= 0 ? Simulated->GetRelativeTransform(FinalComponentPose[Parent]) : *Simulated;
			FinalComponentPose[Index.GetInt()] = *Simulated;
		}
		else
		{
			FinalComponentPose[Index.GetInt()] = Parent >= 0 ? Output.Pose[Index] * FinalComponentPose[Parent] : Output.Pose[Index];
		}
	}
	Output.Pose.NormalizeRotations();
}
